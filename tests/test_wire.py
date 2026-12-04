"""Bytes actually sent on the socket, counted by a proxy between a real server and a client."""

import asyncio
import json

import uvicorn
import websockets

from citycare.agents.runner import AgentRunner
from citycare.api.app import create_app
from citycare.api.service import SimulationService
from citycare.llm.provider import MockProvider
from citycare.weather.provider import MockWeatherProvider
from citycare.weather.service import WeatherService

LIMIT = 20 * 1024


class Frames:
    """Reads the server's side of one connection and records the length of every frame."""

    def __init__(self) -> None:
        self.buffer = b""
        self.upgraded = False
        self.sizes: list[int] = []

    def feed(self, data: bytes) -> None:
        self.buffer += data
        if not self.upgraded:
            head, mark, rest = self.buffer.partition(b"\r\n\r\n")
            if not mark:
                return
            assert b"permessage-deflate" in head
            self.upgraded, self.buffer = True, rest
        while len(self.buffer) >= 2:
            length, header = self.buffer[1] & 0x7F, 2
            if length >= 126:
                header = 4 if length == 126 else 10
                if len(self.buffer) < header:
                    return
                length = int.from_bytes(self.buffer[2:header], "big")
            if len(self.buffer) < header + length:
                return
            if self.buffer[0] & 0x0F in (0, 1, 2):  # data frames, not pings
                self.sizes.append(header + length)
            self.buffer = self.buffer[header + length :]


async def measure(service: SimulationService) -> dict[str, list[tuple[int, int]]]:
    """(wire bytes, JSON bytes) of every message through one scripted demo and a reconnect."""
    config = uvicorn.Config(create_app(service, tick=False), port=0, log_level="warning")
    server = uvicorn.Server(config)
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    while service.engine is None:
        await asyncio.sleep(0.1)

    connections: list[Frames] = []

    async def relay(reader, writer):
        upstream_reader, upstream_writer = await asyncio.open_connection("127.0.0.1", port)
        frames = Frames()
        connections.append(frames)

        async def pipe(source, target, watch=None):
            while data := await source.read(65536):
                if watch:
                    watch.feed(data)
                target.write(data)
                await target.drain()
            target.close()

        await asyncio.gather(
            pipe(reader, upstream_writer),
            pipe(upstream_reader, writer, frames),
            return_exceptions=True,
        )

    proxy = await asyncio.start_server(relay, "127.0.0.1", 0)
    address = f"ws://127.0.0.1:{proxy.sockets[0].getsockname()[1]}/ws"
    seen: dict[str, list[tuple[int, int]]] = {}

    async def read(socket, frames, count):
        for _ in range(count):
            text = await asyncio.wait_for(socket.recv(), 30)
            kind = json.loads(text)["type"]
            seen.setdefault(kind, []).append((frames.sizes.pop(0), len(text.encode())))

    async def drain(socket, frames):
        queue = next(iter(service.clients))
        while not queue.empty():
            await asyncio.sleep(0)
        while True:
            try:
                text = await asyncio.wait_for(socket.recv(), 0.01)
            except TimeoutError:
                return
            kind = json.loads(text)["type"]
            seen.setdefault(kind, []).append((frames.sizes.pop(0), len(text.encode())))

    await service.reset("sept_2022", run=False)
    async with websockets.connect(address, max_size=None) as socket:
        await read(socket, connections[-1], 2)
        await service.reset("sept_2022", run=True, scripted=True)
        await drain(socket, connections[-1])
        while service.running:
            service.advance()
            await drain(socket, connections[-1])

    seen["reconnect"] = []
    async with websockets.connect(address, max_size=None) as socket:
        for _ in range(2 + len(service.desk.listing())):
            text = await asyncio.wait_for(socket.recv(), 30)
            seen["reconnect"].append((connections[-1].sizes.pop(0), len(text.encode())))

    proxy.close()
    server.should_exit = True
    await serving
    return seen


def test_no_socket_message_exceeds_20_kb_on_the_wire(tmp_path):
    weather = WeatherService(MockWeatherProvider(), tmp_path / "weather.json")
    service = SimulationService(AgentRunner(MockProvider(), background=False), weather=weather)

    seen = asyncio.run(measure(service))

    for kind, sizes in sorted(seen.items()):
        print(f"{kind:15} n={len(sizes):4} wire max {max(w for w, _ in sizes):6} "
              f"json max {max(j for _, j in sizes):6}")  # fmt: skip
    assert len(seen["tick"]) > 500 and "report" in seen
    assert max(wire for sizes in seen.values() for wire, _ in sizes) < LIMIT
    # The starting snapshot is also under the limit before compression.
    assert seen["snapshot"][0][1] < LIMIT
