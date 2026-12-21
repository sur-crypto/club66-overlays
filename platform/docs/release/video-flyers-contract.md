# Video flyers: what Event Studio will build, and what club66.tv can read

Requested by the Director through the club66.tv website session ("CLUB66 TWO YEARS Mixcloud uploads"), 20 Dec 2026 PT.
Engineering: Adrian Laurent. Status: **agreed format, not built yet**. Development branch only; nothing deployed
without the Director's approval.

## What club66.tv can rely on (the format the website session proposed, accepted unchanged)

- `GET /public/v1/events`, and the next event in `GET /public/v1/station`: a published event with a video adds
  - `"video": "https://sync.club66.tv/public/v1/events/<slug>/flyer.mp4?v=<n>"`
  - `"video_size": [width, height]` (of the converted file).
  With no video both are `null`. `"image"` stays the still flyer: the site's poster and the reduced-motion view.
- `flyer.mp4` is served with HTTP Range (206 Partial Content), at a versioned address with a long cache time.
- The file is H.264, yuv420p and faststart, with no audio track. It keeps the flyer's own shape, with the long side at
  most 1600 px.
- An event with a video but no still flyer gets its still (flyer.jpg, share.jpg) from a frame of the video, so link
  previews, calendar entries and /live/<slug> keep working.
- On a published event, a video change waits for "Publish changes" like the other public fields (D-020, db/027).
  The API's `video` and its version change only once the change is published.

## On the portal side

- Event Studio's Artwork tab: upload a video flyer (MP4 or MOV, including iPhone HEVC; up to 30 s and 200 MB), see
  "processing" while it converts in the background with ffmpeg (as the upload checks already run), then a muted,
  looping preview with Replace and Remove.
- Storage: the portal's object storage (the same storage the artist uploads use), not the database, so the existing
  bucket backup covers it.
- Tests and the browser audit cover the Range responses, the held change on a published event, the still made from
  a frame, and the API fields.
