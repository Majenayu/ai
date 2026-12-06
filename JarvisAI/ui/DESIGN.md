# Sunday HUD design brief

## Direction

An original desktop control surface for Sunday: precise, calm, and instrument-like
rather than a film prop. Use negative space, measured alignment, a restrained
glow, and typography that keeps real status and conversation easy to scan. No
film logos, character marks, screenshots, or copied artwork.

## Research references

These are visual/technical references only. No source code or artwork is
vendored from them.

| Reference | License | Design takeaway |
| --- | --- | --- |
| [Arwes](https://github.com/arwes/arwes) | MIT | Thin outlined panels, restrained sci-fi labeling, and motion used as interface feedback. The project is marked no longer maintained; this is inspiration, not a dependency. |
| [audio_reactive_visualizer](https://github.com/gztes/audio_reactive_visualizer) | MIT | A central radial visual can respond to measured audio amplitude; Sunday will use its own small Canvas 2D renderer and backend mic level, not browser microphone access. |
| [Rajdhani](https://github.com/google/fonts/tree/main/ofl/rajdhani) | SIL Open Font License 1.1 | Distinctive, compact display face for headings, state labels, and tabular telemetry. |
| [Inter](https://github.com/google/fonts/tree/main/ofl/inter) | SIL Open Font License 1.1 | Highly legible body face for chat, controls, and longer error/help text. |

Research checked the project license files at
[Arwes LICENSE](https://raw.githubusercontent.com/arwes/arwes/master/LICENSE),
[visualizer LICENSE](https://raw.githubusercontent.com/gztes/audio_reactive_visualizer/main/LICENSE),
[Rajdhani OFL](https://raw.githubusercontent.com/google/fonts/main/ofl/rajdhani/OFL.txt),
and [Inter OFL](https://raw.githubusercontent.com/google/fonts/main/ofl/inter/OFL.txt).
Only the two OFL font files and their license notices will be bundled.

## Palette and type

- Background: `#05070d`, with layered panels in `#0a0f1c` and `#0d1624`.
- Primary signal: cyan `#00e5ff`; secondary teal `#33ffcc`.
- State accents: ready `#00ff88`, listening `#ff0040`, speaking `#4080ff`,
  offline `#ffd700`, thinking/recognizing `#ffd166`.
- Use glow only around the core, active state, and focus rings. Panel edges are
  1px low-contrast lines with small cyan corner brackets; no heavy blur.
- Rajdhani for display labels and tabular numbers; Inter for controls,
  conversation, and supporting text. Use system fallbacks if font loading fails.

## Layout

The window is a flexible 16:9-inspired canvas, not a fixed-size poster:

1. A 56px top bar for S.U.N.D.A.Y., real clock/date, and backend connection.
2. A three-column central workspace: conversation (left), animated core
   (center), and telemetry (right). The center gets the widest share.
3. A compact bottom command dock for input and working controls.

The center workspace uses `min-height: 0` and scrollable conversation content.
Below 1120px, the telemetry panel becomes a compact strip and the columns
rebalance rather than clipping. At narrow window widths panels stack. Controls
remain visible at 1366x768 and 1920x1080 and tolerate Windows DPI scaling.
The existing transparent Tk mini orb is outside this redesign and must remain
visually and behaviorally unchanged.

## Motion rules

Canvas 2D motion is driven only by backend state and values. Animate with
`requestAnimationFrame`, cap work to the visible window, and smooth real
microphone level using a fast attack and slower release. All transitions ease
over 200–400ms.

| Backend state | Core behavior |
| --- | --- |
| Ready/idle | Slow counter-rotating rings (20–60 seconds per revolution), with a subtle four-second breathing glow. |
| Listening | Rings contract; a red radial pulse follows the smoothed real `mic_level`. |
| Recognizing | One amber scan arc sweeps briefly. |
| Thinking/processing | Amber segmented arcs rotate faster; elapsed time advances from the actual thinking event and the configured turn budget. |
| Speaking | Blue ripples radiate while the actual speech state is active. Reply text appears only after the backend emits `speaking`. |
| Confirmation | Gold warning ring and countdown use the backend action and `expires_at`. |
| Error/offline | Slow, desaturated core plus a factual error/offline card and restart action. |

Reduced motion stops rotation, ripples, and typing effects while preserving
state changes and live values. Demo mode is visibly labelled and uses synthetic
events only for visual review; normal mode never synthesizes telemetry.
