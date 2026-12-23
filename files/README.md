# Runtime asset manifest

The folders under `files/` hold user-provided runtime assets and are deliberately
untracked in version control (see `.gitignore`). This document lists, abstractly,
which asset groups belong here and the filename patterns the renderer expects.
No asset is redistributed with the repository; supply your own copies under the
terms of their source.

## Expected layout

- `char_icons/<id>_icon.png` — partner portrait icons used as header avatars,
  one file per numeric character id. `unknown_icon.png` is the fallback avatar.
- `banners/*.png` — player banner ribbons (seasonal/monthly sets plus course
  banners). `course_banner_1.png` is the fallback ribbon when a user has none.
- `world_bg/<n>_b.jpg` — background plates numbered `0`..`10`, selected per map
  theme; plate `0` is the default.
- `rating_bg/rating_<0-7>.png` — potential tier plates, one per rating band.
- `grade_mini/{ex,explus,aa,a,b,c,d,pure}.png` — clear-grade glyphs drawn inside
  the card badge diamond; `pure.png` covers perfect scores.
- `arcaea_logo.png` — transparent series wordmark lockup shown in the poster
  header.
- `Exo-Medium.ttf`, `GeosansLight.ttf` — body font and display font for names.

## Fallback behaviour

Every group above except the logo and the two fonts has a documented fallback
(default ribbon, unknown avatar, plate `0`). Missing folders therefore degrade
gracefully instead of failing; the logo and fonts must be present for the header
and name rendering to look as designed.