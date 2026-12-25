# Streams every channel of channels.json to Icecast and reports track starts.
# The contract is in docs/agents/streaming.md.

settings.log.level := 3

# Webhook requests to a slow server must not delay the exact starts of the schedule.
settings.scheduler.fast_queues := 2

# A channel is about 50 sources, the default limit of this warning.
settings.clock.leak_warning := 100

settings.charset.encodings := ["UTF-8", "CP1251", "ISO-8859-1", "UTF-16"]

# The native ID3 parser garbles UTF-16 comments, so FFmpeg wins where both read a tag.
settings.request.metadata_decoders.priorities.ffmpeg := 2

def required(name) =
  value = environment.get(name)
  if value == "" then error.raise(error.not_found, "#{name} is required") end
  value
end

icecast_host = environment.get(default="icecast", "UYERADIO_ICECAST_HOST")
icecast_port = int_of_string(environment.get(default="8000", "UYERADIO_ICECAST_PORT"))
icecast_password = required("UYERADIO_ICECAST_SOURCE_PASSWORD")
webhook_url = environment.get(default="http://server:8020/internal/tracks", "UYERADIO_TRACK_WEBHOOK_URL")
webhook_secret = required("UYERADIO_STREAM_SECRET")

channels_file = "/etc/uyeradio/channels.json"
playlists_dir = "/playlists"
healthy_file = "/tmp/healthy"
playlist_check_interval = 5.
report_interval = 30.
crossfade_time = 10.

# Runs `f` repeatedly. An error is logged and does not stop the next run.
def run_every(~fast=true, ~label, interval, f) =
  def run() =
    try
      f()
    catch e do
      log.severe(label=label, "#{e}")
    end
  end

  thread.run(fast=fast, every=interval, run)
end

def crossfade_tracks(tracks) =
  crossfade(fade_out=5., fade_in=7., duration=crossfade_time, tracks)
end

%include "tags.liq"
%include "playlist.liq"
%include "fallback.liq"
%include "schedule.liq"
%include "webhook.liq"

connected = ref([])

def add_channel(channel) =
  tracks = metadata.map(clean_tags, watched_playlist(channel.slug))

  tracks = channel.crossfade ? crossfade_tracks(tracks) : tracks

  scheduled = schedule(channel.slug, overlap=channel.crossfade ? crossfade_time : 0.)
  filler = source.available(white_noise(), scheduled.in_airing)

  # Not track sensitive: music returns as soon as a playable track appears.
  unscheduled = fallback(id="#{channel.slug}.unscheduled", track_sensitive=false, [filler, tracks, fallback_tone()])
  radio =
    fallback(
      id="#{channel.slug}.switch", track_sensitive=false, [scheduled.tracks, amplify(scheduled.fade, unscheduled)]
    )

  # After the crossfade, so a track starts when its fade-in becomes audible.
  radio.on_track(synchronous=true, track_reporter(channel.slug))

  mount =
    output.icecast(
      %mp3(bitrate=320, samplerate=44100, stereo=true),
      id="#{channel.slug}.icecast",
      host=icecast_host,
      port=icecast_port,
      password=icecast_password,
      mount=channel.slug,
      name="uyeradio #{channel.slug}",
      public=false,
      # "artist - title", the only text field Icecast keeps for MP3.
      icy_metadata=["song"],
      radio
    )

  mount.on_connect(synchronous=true, {connected := [channel.slug, ...connected()]})
  mount.on_disconnect(synchronous=true, {connected := list.filter(fun (slug) -> slug != channel.slug, connected())})
end

let json.parse ({channels} : {channels: [{slug: string, crossfade: bool}]}) = file.contents(channels_file)
list.iter(add_channel, channels)

# The image healthcheck expects this file to be recent.
run_every(
  label="health",
  10.,
  {if list.length(connected()) == list.length(channels) then file.write(data="", healthy_file) end}
)
