"""Render the Airmate character animation with system Python, Cairo and Rsvg."""

import math
from pathlib import Path

import cairo
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Rsvg

OUT = Path(__file__).resolve().parents[1] / "desktop/sprites"
COLORS = {
    "ready": "#75f5ff", "listen": "#8effb3", "work": "#7edbff",
    "approve": "#ffd161", "done": "#8dffcf", "error": "#ff9386",
}


def sprite(state, frame):
    t = math.tau * frame / 12
    a, b = math.sin(t), math.cos(t)
    y = 2.6 * a
    tilt = (2 if state == "ready" else 4) * b
    accent = COLORS[state]
    eyes = ""
    for x in (39, 59):
        if state == "done":
            eyes += f'<path d="M{x-5} 42 q5 -9 10 0"/>'
        elif state == "error":
            eyes += f'<path d="M{x-4} 35 l8 8 m0 -8 l-8 8"/>'
        elif state == "listen":
            for j in (-1, 0, 1):
                h = 1.5 + (4.5 if j else 7) * abs(math.sin(2*t + j*2 + x))
                eyes += f'<path d="M{x+4*j} {39-h} v{2*h}"/>'
        elif state == "approve":
            eyes += f'<circle cx="{x}" cy="39" r="4.4"/>'
        elif state == "ready" and frame == 10:
            eyes += f'<path d="M{x-3} 40 h6"/>'
        else:
            u = x + (4*a if state == "work" else 0.8*b)
            eyes += f'<rect x="{u-2.9}" y="33" width="5.8" height="12" rx="3" fill="{accent}" stroke="none"/>'
    hand = -104 + 27*a if state == "done" else -23 + 12*a
    beam = 7 + 4 * abs(math.sin(2*t)) if state == "work" else 4 + 2*b
    badge = ""
    if state == "approve":
        badge = f'<g transform="translate(78 {14-y}) rotate(9)"><circle r="10" fill="#ffc245"/><path d="M0 -5 v5 m0 5 v0.1" stroke-width="3.6"/></g>'
    if state == "done":
        badge = f'<path d="M14 19 l2 -6 2 6 6 2 -6 2 -2 6 -2 -6 -6 -2Z" fill="#ffd450" stroke-width="1.5" transform="translate(0 {3*a})"/>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">
<defs>
  <linearGradient id="suit" x2=".2" y2="1"><stop stop-color="white"/><stop offset=".7" stop-color="#eef8ff"/><stop offset="1" stop-color="#91b4e4"/></linearGradient>
  <linearGradient id="glass" x2=".4" y2="1"><stop stop-color="#3763a5"/><stop offset=".5" stop-color="#173563"/><stop offset="1" stop-color="#0a1734"/></linearGradient>
</defs>
<g transform="translate(0,{y}) rotate({tilt},48,48)" stroke="#102442" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round">
  <path fill="{accent}" d="M41 75 L48 {78+beam} 55 75Z"/>
  <path fill="#558bff" d="M39 58 Q21 {55+6*b} 8 {68-5*a} L23 {67-4*a} 19 {75-4*a} Q31 68 41 67Z"/>
  <rect x="37" y="58" width="22" height="20" rx="7" fill="#4876c2"/>
  <path d="M32 56 H64 L60 71 Q48 79 36 71Z" fill="url(#suit)"/>
  <path d="M44 66 H52 L48 70Z" fill="#356bd8" stroke-width="1.8"/>
  <g transform="translate(33 58) rotate({23+12*b})"><rect x="-6" y="0" width="12" height="15" rx="6" fill="url(#suit)"/></g>
  <g transform="translate(63 58) rotate({hand})"><rect x="-6" y="0" width="12" height="17" rx="6" fill="url(#suit)"/></g>
  <path d="M46 21 L{44+3*b} 11" fill="none"/>
  <circle cx="{44+3*b}" cy="10" r="4.6" fill="#ffbe45"/>
  <rect x="13" y="32" width="70" height="19" rx="7" fill="#579aff"/>
  <rect x="19" y="17" width="58" height="45" rx="21" fill="url(#suit)"/>
  <rect x="25" y="25" width="48" height="29" rx="14" fill="url(#glass)" stroke-width="2.1"/>
  <path d="M31 32 Q34 28 40 28" stroke="#a8dcff" stroke-width="1.9" fill="none"/>
  <g stroke="{accent}" fill="none" stroke-width="{2.4 if state=='listen' else 3.4}">{eyes}</g>
  <path d="M45 46 q3 {3 if state!='error' else -3} 6 0" stroke="{accent}" stroke-width="1.8" fill="none"/>
  {badge}
</g></svg>"""


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for state in COLORS:
        for frame in range(12):
            handle = Rsvg.Handle.new_from_data(sprite(state, frame).encode())
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 96, 96)
            viewport = Rsvg.Rectangle()
            viewport.width = viewport.height = 96
            handle.render_document(cairo.Context(surface), viewport)
            surface.write_to_png(str(OUT / f"{state}-{frame}.png"))
