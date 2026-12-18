# DESIGN.md — HookWatch (Dev Console)

## Product
A technical dashboard for developers to inspect outgoing webhooks, debug failed deliveries, and check JSON payloads. Developers open it when something breaks in production—clarity and scannability matter most.

## Principles
- **Signal over decoration:** Status codes (`200`, `500`), timestamps, and endpoint URLs must be readable in one glance without rainbow badges.
- **Technical precision:** Align numbers, IDs, and URLs cleanly using tabular/monospace typography rather than wrapping everything in boxes.
- **Calm under pressure:** Never use loud promotional gradients or blinking/bright warning boxes when showing an error state.

## Voice
Concise, factual engineering English. Say "3 failed deliveries in the last hour" instead of "OH NO! Your webhooks are failing!".

## Colour
- `--color-bg`: `#FBF9F5` (warm editorial paper background)
- `--color-surface`: `#FFFFFF` (clean panel/table surface)
- `--color-border`: `#E7E5E4` (crisp 1px divider)
- `--color-ink`: `#18181B` (primary charcoal text)
- `--color-muted`: `#71717A` (timestamps, secondary metadata)
- `--color-accent`: `#C2410C` (burnt terracotta—primary actions and active tab only)
- `--color-danger`: `#DC2626` (failed `500`/`404` delivery states only)

## Type
- `--font-sans`: `system-ui, -apple-system, sans-serif`
- `--font-mono`: `ui-monospace, SFMono-Regular, Menlo, monospace` (strictly for URLs, event IDs, HTTP codes, and JSON payloads)

## Shape & Surface
- `--radius-panel`: `6px`
- `--radius-btn`: `4px`
- Flat surfaces separated by `1px solid #E7E5E4` hairlines; zero drop shadows and zero dashed borders.

## Do / Don't
- **Don't:** Never use gradients, drop shadows, or dashed borders—*why:* they add visual noise to dense debugging screens.
- **Don't:** Never mix multiple bright rainbow pill badges in the same row—*why:* colour should only mark actual failures (`--color-danger`), not every neutral tag.
- **Don't:** Never let wide tables or `<pre>` JSON blocks overflow on mobile (`390px`)—*why:* developers often check alerts from their phone.
- **Do:** Format HTTP status codes (`200 OK`, `500 ERR`) and URLs in `--font-mono`.
- **Do:** Keep action buttons restrained; group secondary actions instead of crowding 3 buttons into every table cell.