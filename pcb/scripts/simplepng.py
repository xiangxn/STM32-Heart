"""Tiny dependency-free PNG canvas for visual debugging of the layout."""
import struct, zlib, math

class Canvas:
    def __init__(self, w, h, bg=(255, 255, 255)):
        self.w, self.h = w, h
        self.buf = bytearray(bytes(bg) * (w * h))
    def _px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i+3] = bytes(color)
    def circle(self, cx, cy, r, color, fill=True, thickness=1):
        if fill:
            r2 = r * r
            for y in range(int(cy - r) - 1, int(cy + r) + 2):
                dy = y - cy
                if abs(dy) > r: continue
                dx = math.sqrt(max(0.0, r2 - dy * dy))
                for x in range(int(cx - dx), int(cx + dx) + 1):
                    self._px(x, y, color)
        else:
            steps = max(12, int(2 * math.pi * r))
            for i in range(steps):
                a = 2 * math.pi * i / steps
                for t in range(thickness):
                    self.circle(cx + (r - t) * math.cos(a), cy + (r - t) * math.sin(a), 0.6, color, True)
    def line(self, x1, y1, x2, y2, color, thickness=1):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        steps = max(1, int(L * 1.5))
        r = max(0, (thickness - 1) / 2.0)
        for i in range(steps + 1):
            t = i / steps
            x = x1 + dx * t; y = y1 + dy * t
            if thickness <= 1:
                self._px(int(round(x)), int(round(y)), color)
            else:
                self.circle(x, y, r + 0.3, color, True)
    def rect(self, x1, y1, x2, y2, color, fill=False, thickness=1):
        if fill:
            for y in range(int(min(y1, y2)), int(max(y1, y2)) + 1):
                for x in range(int(min(x1, x2)), int(max(x1, x2)) + 1):
                    self._px(x, y, color)
        else:
            self.line(x1, y1, x2, y1, color, thickness)
            self.line(x2, y1, x2, y2, color, thickness)
            self.line(x2, y2, x1, y2, color, thickness)
            self.line(x1, y2, x1, y1, color, thickness)
    def save(self, path):
        raw = bytearray()
        for y in range(self.h):
            raw.append(0)
            raw += self.buf[y * self.w * 3:(y + 1) * self.w * 3]
        def chunk(tag, data):
            c = struct.pack('>I', len(data)) + tag + data
            return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', self.w, self.h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b'')
        open(path, 'wb').write(png)

class View:
    def __init__(self, canvas, xmin, ymin, xmax, ymax, pad=10):
        self.c = canvas
        self.sx = (canvas.w - 2 * pad) / (xmax - xmin)
        self.sy = (canvas.h - 2 * pad) / (ymax - ymin)
        self.s = min(self.sx, self.sy)
        self.x0, self.y0 = xmin, ymin
        self.ox = pad; self.oy = pad
    def xy(self, x, y):
        return (self.ox + (x - self.x0) * self.s, self.oy + (y - self.y0) * self.s)
    def line_mm(self, x1, y1, x2, y2, color, wmm=0.2):
        a = self.xy(x1, y1); b = self.xy(x2, y2)
        self.c.line(a[0], a[1], b[0], b[1], color, max(1, int(round(wmm * self.s))))
    def circle_mm(self, x, y, rmm, color, fill=True):
        a = self.xy(x, y)
        self.c.circle(a[0], a[1], rmm * self.s, color, fill)
    def rect_mm(self, x1, y1, x2, y2, color, fill=False, wmm=0.15):
        a = self.xy(x1, y1); b = self.xy(x2, y2)
        self.c.rect(a[0], a[1], b[0], b[1], color, fill, max(1, int(round(wmm * self.s))))
