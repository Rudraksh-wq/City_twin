"""Run the scripted demo without a screen and print its timeline and final impact."""

import asyncio
import tempfile
from pathlib import Path

from citycare.agents.runner import AgentRunner
from citycare.api.service import DEFAULT_SPEED, SimulationService
from citycare.llm.provider import MockProvider
from citycare.weather.provider import MockWeatherProvider
from citycare.weather.service import WeatherService

SHOWN = ("plan_approved", "report", "road_closed", "hidden_surge", "access")


async def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        weather = WeatherService(MockWeatherProvider(), Path(folder) / "weather.json")
        service = SimulationService(AgentRunner(MockProvider(), background=False), weather=weather)
        service.build()
        await service.reset("sept_2022", run=True, scripted=True)
        seen, drafts = 0, 0
        while service.running:
            service.advance()
            engine = service.engine
            for event in engine.events[seen:]:
                if event["kind"] in SHOWN or (event["kind"] == "flood_closed" and seen < 40):
                    print(f"{engine.time_s / DEFAULT_SPEED:5.1f} s  {event['message']}")
            seen = len(engine.events)
            drafts = max(drafts, len(service.drafts.prealerts))
        print("impact:", service.engine.impact())
        print("most pre-alert drafts at once:", drafts)


if __name__ == "__main__":
    asyncio.run(main())
