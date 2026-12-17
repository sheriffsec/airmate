"""Draw the Airmate cloud and its folded wing from curves, light and motion."""

from math import cos, pi, sin, tau
from pathlib import Path
import subprocess

import cairo
import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Rsvg

OUT = Path(__file__).resolve().parents[1] / "desktop"
STATES = {
    "ready": ("#60f4ff", "#5195ff", "#776eff"),
    "work": ("#62f3ff", "#7286ff", "#9c56ff"),
    "listen": ("#5dfddc", "#10bfdc", "#338afc"),
    "approve": ("#fff697", "#ffb63d", "#ff765b"),
    "done": ("#b0ffc0", "#3ee4bd", "#149cca"),
    "error": ("#ffbdcb", "#ff778f", "#cf5ea5"),
}


def cloud(t, state):
    # A rounded, asymmetric orbit. The two ripples travel at different speeds.
    points = []
    for i in range(160):
        a = tau * i / 160
        wave = 0.048 * cos(4*a - t - 0.3) + 0.025 * sin(3*a + t + 0.6)
        r = (37 + 1.2*sin(t)) * (1 + wave)
        if state == "listen":
            r += 1.5 * sin(7*a + 2*t)
        points.append(f"{r*cos(a):.2f},{r*sin(a):.2f}")
    return "M" + " L".join(points) + "Z"


def mark(state, t):
    a = sin(t)
    if state == "listen":
        bars = []
        for n in range(-2, 3):
            h = 3 + (11-3*abs(n)) * (1+sin(2*t + 1.6*n))/2
            bars.append(f'<path d="M{n*6.6} {-h}V{h}"/>')
        return '<g stroke-width="4.3">' + "".join(bars) + "</g>"
    if state == "done":
        return f'<path d="M-13 0L-4 9L14 -10" transform="scale({1+0.08*a})"/>'
    if state == "approve":
        return f'<path d="M-8 -7C-7 -17 10 -17 9 -7C9 0 0 0 0 5M0 13v0.2" transform="rotate({6*a})"/>'
    if state == "error":
        return f'<path d="M0 -13V3M0 13v.1" transform="rotate({8*sin(2*t)})"/>'
    if state == "work":
        return f'<g transform="rotate({t*360/tau})"><path d="M-13 0A13 13 0 0 1 8 -10"/><path d="M13 0A13 13 0 0 1 -8 10" opacity=".55"/></g>'
    return f"""<g transform="rotate({-5+5*a}) translate(0 {1.4*a})" stroke="none">
    <path d="M-18 0 Q-20 -3 -16 -5 L15 -14 Q21 -16 18 -10 L6 15 Q4 19 1 15 L-4 6 L8 -6 L-7 3Z" fill="url(#ink)"/>
    <path d="M-4 6L8 -6L0 11Z" fill="#2959c9"/>
    </g>"""


def frame(state, i):
    t = tau*i/12
    light, middle, shade = STATES[state]
    curve = cloud(t, state)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">
    <defs>
      <radialGradient id="pearl" cx=".47" cy=".49" r=".53" fx="{.53+.09*sin(t)}" fy="{.3+.06*cos(t)}">
        <stop stop-color="#e7ffff"/><stop offset=".33" stop-color="{light}"/>
        <stop offset=".66" stop-color="{middle}"/><stop offset=".8" stop-color="{shade}"/>
        <stop offset=".94" stop-color="#cbf4ff"/><stop offset="1" stop-color="white"/>
      </radialGradient>
      <linearGradient id="light" x2=".23" y2="1">
        <stop stop-color="white" stop-opacity=".95"/><stop offset=".65" stop-color="{light}" stop-opacity=".05"/>
        <stop offset="1" stop-color="#9ce2ff" stop-opacity=".23"/>
      </linearGradient>
      <linearGradient id="ink" x2=".3" y2="1">
        <stop stop-color="#075685"/><stop offset="1" stop-color="#0b154f"/>
      </linearGradient>
    </defs>
    <g transform="translate(48 {47+1.6*sin(t)})" stroke-linejoin="round">
      <path d="{curve}" transform="translate(0 2)" fill="#123386" stroke="#07276a" opacity=".18" stroke-width="5"/>
      <path d="{curve}" fill="url(#pearl)" stroke="#213b81" stroke-opacity=".65" stroke-width="3.6"/>
      <path d="{curve}" fill="url(#light)" stroke="#efffff" stroke-width="2.5"/>
      <path d="{curve}" fill="none" stroke="#ffffff" opacity=".41" stroke-width="1.8" transform="scale(.91 .9)"/>
      <path d="M-27 -13Q-20 -30 -3 -30" fill="none" stroke="white" opacity=".76" stroke-width="3.6" stroke-linecap="round" transform="rotate({10*cos(t)})"/>
      <g opacity="{.68+.29*cos(t)}" transform="translate(20 15) scale({.93+.21*sin(t)})" fill="white">
        <path d="M0 -7 Q1 -1 6 0 Q1 1 0 7 Q-1 1 -6 0 Q-1 -1 0 -7"/>
      </g>
      <g stroke="#0a2861" stroke-linecap="round" stroke-linejoin="round" stroke-width="5.5" fill="none">{mark(state,t)}</g>
    </g></svg>"""


if __name__ == "__main__":
    sprites = OUT / "sprites"
    sprites.mkdir(exist_ok=True)
    frames = []
    for state in STATES:
        for i in range(12):
            svg = frame(state, i)
            if state == "ready" and i == 0:
                (OUT / "airmate.svg").write_text(svg + "\n")
            image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 96, 96)
            viewport = Rsvg.Rectangle()
            viewport.width = viewport.height = 96
            Rsvg.Handle.new_from_data(svg.encode()).render_document(cairo.Context(image), viewport)
            frames.append(str(sprites / f"{state}-{i}.png"))
            image.write_to_png(frames[-1])
    subprocess.run(["convert", "-delay", "11", "-dispose", "Background", *frames, "-loop", "0", str(OUT / "companion.gif")], check=True)
