/** Frame counter for the development overlay. */
let frames = 0;
let since = 0;

export const perf = {
  fps: 0,
  frame(now: number) {
    frames++;
    if (now - since >= 1000) {
      this.fps = Math.round((frames * 1000) / (now - since));
      frames = 0;
      since = now;
    }
  },
};
