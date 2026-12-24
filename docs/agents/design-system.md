# Design system

The look of the client is that of the original Flask radio (`uyebar_radio`): black screens, wheat Silom text, grey raised keys, and covers tinted and stacked in depth. Rules for writing it in code are in [Styling](styling.md). Values live in [`tokens.css`](../../client/src/app/styles/tokens.css).

## Principles

- One to one with the original at desktop sizes. Phones and light theme are not supported.
- Nothing scrolls but the sidebar and the track lists, and their scrollbars are hidden.
- Depth comes from three layers of the same kind of picture: sharp in front, blurred and dimmed behind.
- Content comes from the server. Channels, links, and tags are never written into a component.

## Color roles

| Role            | Tokens                                             | Use                                                        |
| --------------- | -------------------------------------------------- | ---------------------------------------------------------- |
| Ground and text | `--color-bg`, `--color-text`, `--color-text-muted` | Black, wheat, grey for tags, bio, and years                |
| Control         | `--color-control`, `--color-control-active`        | Keys and `del` marks; the darker fill is hover or a choice |
| Hover, press    | `--color-hover`, `--color-pressed`                 | Goldenrod under the pointer, red while pressed or marked   |
| Channel         | `--color-channel-red`, `-blue`                     | The channel number; the mask is tinted to match            |
| Home words      | `--color-logo-hover-1`…`3`                         | Green, goldenrod, red for `Beauty. Audacity. Luck.`        |
| Lost page link  | `--color-link-hover`                               | The only blue underlined link                              |

## Type

One face, `--font-base`: Silom (`app/styles/silom.woff2`), then Tahoma for characters Silom lacks, such as Cyrillic. Silom has one weight.

The root size grows with the viewport width and most sizes are in rem:

| Viewport width up to | 1440 | 1680 | 1920 | 2560 | 3072 | 4096 | wider |
| -------------------- | ---- | ---- | ---- | ---- | ---- | ---- | ----- |
| `--font-size-root`   | 16px | 18px | 22px | 28px | 34px | 42px | 52px  |

`--font-size-body` stays 52px at every width: spaces and line boxes of the layout depend on it, so text always sets its own size. `--font-size-bio` and the not-found sizes are fixed pixels, as in the original.

## Layout

- `/` and the not-found page are a centered block on black (`CenteredScreen`), without the frame.
- Other pages sit in the frame: a fixed sidebar (20vw, at least 288px), the page to its right (`Stage`), and a footer of 4vh.
- A page has two columns of `50vh` (at least 450px). The left one holds `InfoBlock` above a square picture; the right one holds the key row above the track's tags or a list.
- The key row ends in a 105px slot. On a channel it holds the volume.
- Sizes of pictures and spacing follow the viewport height; horizontal offsets follow its width. Below 1445px the sidebar keeps its minimal width.

## States

| Element       | Hover                  | Press or choice                                  |
| ------------- | ---------------------- | ------------------------------------------------ |
| Key           | Darker, goldenrod text | Red text, shadow gone, moved by `--button-press` |
| Disabled key  | No change              | Darker fill, wheat text (`save` once saved)      |
| Number, file  | Darker (number)        | Darker fill while it is the chosen avatar source |
| Track in edit | Darker `del`           | Red `del` when checked                           |
| Text link     | Goldenrod              | Red on the title screen                          |

Keyboard focus draws `--outline-focus`.

## Components

| Component                      | Use                                                                   |
| ------------------------------ | --------------------------------------------------------------------- |
| `Button`, `ButtonLink`         | A raised key; `reload` for addresses of the server, such as `/auth/*` |
| `ButtonRow`                    | Keys in a row: `bar` (with the end slot), `form`, `centered`          |
| `VolumeSlider`                 | Volume from 0 to 1                                                    |
| `Stage`, `Column`, `InfoBlock` | The page area and its two columns                                     |
| `FrontCover`, `BackCovers`     | A tinted sleeve and the two behind it, `red` or `blue`                |
| `HeroArt`, `HeroBackdrop`      | The station art of the home page                                      |
| `CenteredScreen`               | Title and not-found screens                                           |
| `TrackPanel`                   | The square scrolling list at the right edge                           |
| `ErrorState`, `Spinner`        | Failure and loading                                                   |
| `Notice`, `NoticeArea`         | A message over the page, with keys that act on it                     |
| `AppLink` (`shared/lib/link`)  | A link between pages that any layer may draw                          |

`SessionLinks` (`entities/user`) draws the account keys, `TagLine` (`entities/channel`) a random selection of tags, `Sidebar` and `Footer` (`widgets`) the frame.

Pictures: `red_mask.jpg`, `blue_mask.jpg` (the red one with red and blue swapped), `border_2.png`, `border_3.png` in `shared/ui/cover-stack`; `uyebar_radio_2.avif` in `shared/ui/hero-stack` (the original JPEG re-encoded at the same size to stay under the repository's 500 KB limit); favicons in `public/`.

## Differences from the original

- Channel 1 is blue: its mask and number.
- The volume takes the empty slot at the end of the key row.
- The menu lists the channels of the server (two), not nine fixed links; `/` is correspondingly shorter.
- A listener's page that is not one's own offers `profile` instead of `__edit`.
- The avatar file accepts JPEG and PNG only.
- The stream connects on `play`; the original played muted from the page load.
- `save` is disabled without a track on air, and stays so for a saved track until the next one.
- `log_out` is a key that sends a request, not a link.
- Failures, a failed login, and a refused name appear as notices at the top (`Notice`), over the layout.
- A visitor on a listener's page sees `Listeners only` with `sign_up` and `sign_in`.

## Comparison with the original

`pnpm test:design` renders every page with sample data (`tests/design/`) at 1440×900, 1920×1080, and 2560×1440 and compares boxes (within 2px), text sizes, and colors with `tests/design/baseline.json`, measured on the original templates. Add an intended difference to `DEVIATIONS` in `compare.spec.ts` with its reason. `DESIGN_SHOTS=<dir>` also saves screenshots; `DESIGN_IMAGES=<dir>` serves `cover-1.jpg`…`avatar-3.jpg` from that folder. The baseline is not regenerated from the new client.
