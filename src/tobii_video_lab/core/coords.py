from dataclasses import dataclass
from math import atan2, degrees


def letterbox(bounds, video):
    x, y, w, h = bounds
    vw, vh = video
    scale = min(w / vw, h / vh)
    width, height = vw * scale, vh * scale
    return x+(w-width)/2, y+(h-height)/2, width, height


@dataclass(frozen=True)
class Geometry:
    screen: tuple  # Physical pixels relative to tracker display.
    mm: tuple
    video: tuple
    rect: tuple

    def project(self, xy, distance):
        if xy is None:
            return [None]*6 + [0, None, None]
        x, y = (v*s for v, s in zip(xy, self.screen))
        l, t, w, h = self.rect
        u, v = (x-l)/w, (y-t)/h
        inside = int(0 <= u < 1 and 0 <= v < 1 and 0 <= x < self.screen[0] and 0 <= y < self.screen[1])
        angles = [degrees(atan2(delta*m/s, distance)) if distance and distance > 0 else None
                  for delta, m, s in zip((x-l-w/2, y-t-h/2), self.mm, self.screen)]
        return [x, y, u, v, u*self.video[0], v*self.video[1], inside, *angles]
