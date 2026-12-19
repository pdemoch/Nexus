# Nexus UI Design System

## Product mode

Nexus is an operational workspace for administrators and planning teams. Interfaces
should make the current system state, available actions, and consequences clear
before adding decorative detail. Show only metrics and statuses supplied by the
service; represent unavailable values as unavailable rather than as zero.

## Visual language

Use the Linea palette already defined in `frontend/src/styles.css`:

| Token | Value | Use |
| --- | --- | --- |
| `--linea-navy` | `#12324a` | Navigation shell and primary headings |
| `--linea-blue` | `#2264a8` | Informational and data-series emphasis |
| `--linea-green` | `#17785c` | Primary actions and active operational states |
| `--linea-green-soft` | `#eaf6f0` | Supporting surfaces for active states |
| `--linea-yellow` | `#e9b847` | Small active-navigation marker |

Use the existing off-white workspace background, white panels, restrained borders,
and soft shadows. Keep color meaningful: pair status colors with text or icons.
The application uses Segoe UI with Arial as a fallback and Lucide icons.

## Layout and hierarchy

- Keep the persistent navigation distinct from the workspace header and content.
- Lead operational screens with real state, then explain the process, then present
  the task controls and supporting history.
- Use panels to group related work, not as decoration around every element.
- Give the primary action the strongest emphasis; secondary actions remain quieter.

## Interaction and accessibility

- Controls must have clear labels, visible keyboard focus, disabled and loading
  states, and a recovery path when an operation fails.
- Do not imply that changing a form value starts a job; dispatch remains an explicit
  action.
- Respect `prefers-reduced-motion` and keep touch targets usable on narrow screens.

## Extraction surface

The extraction workflow uses the **Manifold Linea** direction: Gobi flows through
the manual manifest into Bronze, where the raw response is preserved. Silver and
Gold are explicitly future stages. Queue and worker values come from the service;
report selection and date presets do not enqueue work until the administrator
chooses the dispatch action.

At widths below 680px, navigation collapses to icons, the process diagram becomes
vertical, date inputs stack, and the dispatch action fills the available width.
Retention labels must reflect the backend catalog rather than a hard-coded UI
assumption.
