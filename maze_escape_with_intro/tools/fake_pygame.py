"""A permissive stand-in for pygame, used ONLY to smoke-test the code paths
when real pygame is not installed. It checks for typos / bad calls into our
own modules; it cannot check real rendering."""
import sys, types


class Rect:
    def __init__(self, *a):
        if len(a) == 1:
            a = tuple(a[0]) if not isinstance(a[0], Rect) else (a[0].x, a[0].y, a[0].w, a[0].h)
        if len(a) == 2:
            (x, y), (w, h) = a
        else:
            x, y, w, h = a
        self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
    left = property(lambda s: s.x); top = property(lambda s: s.y)
    right = property(lambda s: s.x + s.w); bottom = property(lambda s: s.y + s.h)
    width = property(lambda s: s.w); height = property(lambda s: s.h)
    centerx = property(lambda s: s.x + s.w // 2); centery = property(lambda s: s.y + s.h // 2)
    center = property(lambda s: (s.centerx, s.centery))
    midtop = property(lambda s: (s.centerx, s.y))
    topleft = property(lambda s: (s.x, s.y))

    def _set(self, name, v):
        if name == "center": self.x, self.y = int(v[0]) - self.w // 2, int(v[1]) - self.h // 2
        elif name == "midright": self.x, self.y = int(v[0]) - self.w, int(v[1]) - self.h // 2
        elif name == "midleft": self.x, self.y = int(v[0]), int(v[1]) - self.h // 2
        elif name == "midtop": self.x, self.y = int(v[0]) - self.w // 2, int(v[1])
        elif name == "midbottom": self.x, self.y = int(v[0]) - self.w // 2, int(v[1]) - self.h
        elif name == "topleft": self.x, self.y = int(v[0]), int(v[1])
        elif name == "topright": self.x, self.y = int(v[0]) - self.w, int(v[1])
        elif name == "bottomright": self.x, self.y = int(v[0]) - self.w, int(v[1]) - self.h
        elif name == "bottomleft": self.x, self.y = int(v[0]), int(v[1]) - self.h
        else: raise AttributeError(name)

    def __setattr__(self, name, v):
        if name in ("x", "y", "w", "h"): object.__setattr__(self, name, v)
        else: self._set(name, v)

    def collidepoint(self, *p):
        p = p[0] if len(p) == 1 else p
        return self.x <= p[0] < self.right and self.y <= p[1] < self.bottom
    def inflate(self, dx, dy): return Rect(self.x - dx // 2, self.y - dy // 2, self.w + dx, self.h + dy)
    def move(self, dx, dy): return Rect(self.x + dx, self.y + dy, self.w, self.h)
    def clip(self, other):                                   # V20 Phase 2: menu_character.ShadowWarrior clips its drawing area
        o = other if isinstance(other, Rect) else Rect(other)
        x0, y0, x1, y1 = max(self.x, o.x), max(self.y, o.y), min(self.right, o.right), min(self.bottom, o.bottom)
        return Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))
    size = property(lambda s: (s.w, s.h))
    midleft = property(lambda s: (s.x, s.centery)); midright = property(lambda s: (s.right, s.centery))
    midbottom = property(lambda s: (s.centerx, s.bottom)); topright = property(lambda s: (s.right, s.y))
    bottomleft = property(lambda s: (s.x, s.bottom)); bottomright = property(lambda s: (s.right, s.bottom))
    def colliderect(self, o): return not (o.right <= self.x or o.x >= self.right or o.bottom <= self.y or o.y >= self.bottom)
    def copy(self): return Rect(self.x, self.y, self.w, self.h)
    def __iter__(self): return iter((self.x, self.y, self.w, self.h))


class Surface:
    def __init__(self, size=(1, 1), flags=0):
        self.size = (int(size[0]), int(size[1]))
    def get_size(self): return self.size
    def get_clip(self): return Rect(0, 0, *self.size)
    def set_clip(self, r): pass
    def subsurface(self, r): return Surface((Rect(r).w, Rect(r).h))
    def get_at(self, p): return (0, 0, 0, 255)
    def set_at(self, p, c): pass
    def get_width(self): return self.size[0]
    def get_height(self): return self.size[1]
    def get_rect(self, **kw):
        r = Rect(0, 0, *self.size)
        for k, v in kw.items(): setattr(r, k, v)
        return r
    def blit(self, *a, **k): return Rect(0, 0, 1, 1)
    def fill(self, *a, **k): return Rect(0, 0, 1, 1)
    def set_alpha(self, *a): pass
    def copy(self): return Surface(self.size)
    def convert_alpha(self): return self
    def convert(self): return self


class Font:
    def __init__(self, size=16): self.size_px = size
    def render(self, text, aa, color, *a): return Surface((max(1, len(text) * self.size_px // 2), self.size_px))
    def size(self, text): return (len(text) * self.size_px // 2, self.size_px)
    def get_height(self): return self.size_px


class Keys:
    def __getitem__(self, k): return False


class Event:
    def __init__(self, type, *a, **kw):
        self.type = type
        if a and isinstance(a[0], dict): kw = dict(a[0], **kw)
        self.__dict__.update(kw)
        self.dict = dict(kw)


_ids = {}
def _const(name):
    return _ids.setdefault(name, len(_ids) + 1000)


class FakePygame(types.ModuleType):
    Rect = Rect; Surface = Surface; Event = Event
    def __getattr__(self, name):
        if name.isupper() or name.startswith("K_"): return _const(name)
        raise AttributeError(name)


def install():
    pg = FakePygame("pygame")
    noop = lambda *a, **k: Rect(0, 0, 1, 1)
    pg.draw = types.SimpleNamespace(**{n: noop for n in ("rect", "circle", "ellipse", "line", "lines", "polygon", "arc")})
    pg.font = types.SimpleNamespace(SysFont=lambda *a, **k: Font(a[1] if len(a) > 1 else 16),
                                    Font=lambda *a, **k: Font(a[1] if len(a) > 1 else 16))
    pg.transform = types.SimpleNamespace(smoothscale=lambda s, size, *a: Surface(size), scale=lambda s, size, *a: Surface(size), rotate=lambda s, ang: Surface(s.size), flip=lambda s, x, y: s)
    pg.mixer = types.SimpleNamespace(pre_init=noop, init=noop, get_init=lambda: None,
                                     Sound=lambda p: types.SimpleNamespace(play=noop, set_volume=noop),
                                     music=types.SimpleNamespace(set_volume=noop, stop=noop, get_busy=lambda: False,
                                                                 load=noop, play=noop))
    pg.display = types.SimpleNamespace(set_mode=lambda size, *a: Surface(size), set_caption=noop, flip=noop)
    pg.image = types.SimpleNamespace(save=noop)
    pg.time = types.SimpleNamespace(Clock=lambda: types.SimpleNamespace(tick=lambda fps: 16))
    pg.event = types.SimpleNamespace(get=lambda: [], Event=Event)
    pg.key = types.SimpleNamespace(get_pressed=lambda: Keys(), name=lambda k: 'x')
    pg.init = noop; pg.quit = noop
    sys.modules["pygame"] = pg
    return pg
