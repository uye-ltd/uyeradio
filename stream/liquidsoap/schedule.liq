# Plays the airings of <playlists dir>/<slug>.schedule.json. The format and the rules are in
# docs/agents/streaming.md.

schedule_tick = 0.25

# How long before the end of a track the next one is prepared; later edits do not change it.
fetch_time = 30.

# How long before its start the first track of an airing is prepared.
staging_time = 15.

# The last seconds of whatever plays before an exact start.
fade_time = 3.

no_airing = {id="", start=0., finish=0., hard=false, tracks=[]}

# Paths that do not start with `/` could name Liquidsoap protocols.
def read_schedule(schedule_path) =
  if
    file.exists(schedule_path)
  then
    let json.parse ({airings} :
      {
        airings: [
          {
            id: string,
            start: float,
            "end" as finish: float,
            hard: bool,
            tracks: [{key: string, path: string, duration: float, play: float?, title: string, artist: string}]
          }
        ]
      }
    ) = file.contents(schedule_path)

    def with_tracks(airing) =
      tracks = list.filter(fun (item) -> string.contains(prefix="/", item.path), airing.tracks)
      airing.{tracks=tracks}
    end

    list.filter(fun (airing) -> airing.tracks != [], list.map(with_tracks, airings))
  else
    []
  end
end

# The place of a track in the schedule travels with its request in one base64 field, so no text
# from the schedule needs quoting.
def track_uri(airing, index, offset) =
  item = list.nth(airing.tracks, index)
  play = (item.play : float?)
  place = {
    airing=airing.id,
    start=airing.start,
    index=index,
    key=item.key,
    title=item.title,
    artist=item.artist
  }
  cue_in = offset > 0. ? ",liq_cue_in=\"#{offset}\"" : ""
  cue_out = null.defined(play) ? ",liq_cue_out=\"#{null.get(play)}\"" : ""
  "annotate:uyeradio_track=\"#{string.base64.encode(json.stringify(compact=true, place))}\"#{cue_in}#{cue_out}:#{item.path}"
end

def track_place(m) =
  let json.parse (place :
    {airing: string, start: float, index: int, key: string, title: string, artist: string}
  ) = string.base64.decode(m["uyeradio_track"])
  place
end

# The title and artist of the schedule win over the tags of the file.
def scheduled_tags(m) =
  place = track_place(m)
  tags = list.filter(fun (tag) -> fst(tag) != "title" and fst(tag) != "artist", clean_tags(m))
  [("title", place.title), ("artist", place.artist), ("airing_id", place.airing), ("track_key", place.key), ...tags]
end

# `overlap` is the length of the crossfade, or 0. Returns the scheduled tracks as `tracks` and the fade before an exact start as `fade`.
# `in_airing` tells whether the time belongs to an airing, with or without a track to play.
def schedule(slug, ~overlap) =
  label = "#{slug}.schedule"
  schedule_path = "#{playlists_dir}/#{slug}.schedule.json"

  airings = ref([])
  loaded = ref((0., 0))
  next_check = ref(0.)

  # The last track taken from the schedule; an index past the end means that the list is used up.
  taken = ref({airing="", start=0., index=0})

  # The last airing that was heard. One without a playable track leaves its time to the rotation.
  heard = ref("")

  # The first track of the next airing, and the URI it was asked for.
  staged = ref({wanted="", index=0, request=null})
  starting = ref(false)

  # The time of the next exact start, while the sound before it fades.
  fade_end = ref(0.)
  fade_tail = ref(false)

  # When the last track ends. The crossfade plays its end after `player` is done with it.
  tail_end = ref(0.)
  in_airing = ref(false)

  def airing_at(t) =
    list.find(default=no_airing, fun (airing) -> airing.start <= t and t < airing.finish, airings())
  end

  def load() =
    current = file_version(schedule_path)
    changed = current != loaded()
    if
      changed
    then
      loaded := current
      airings := read_schedule(schedule_path)
      log.important(label=label, "Schedule changed: #{list.length(airings())} airings")
    end
    changed
  end

  # Skips the tracks that do not play.
  def rec prepare(player, airing, index, offset) =
    if
      index >= list.length(airing.tracks)
    then
      {index=index, request=null}
    else
      candidate = request.create(track_uri(airing, index, offset))
      if
        request.resolve(content_type=player, candidate)
      then
        {index=index, request=null(candidate)}
      else
        log.severe(label=label, "Skipped a broken track: #{list.nth(airing.tracks, index).path}")
        request.destroy(candidate)
        prepare(player, airing, index + 1, 0.)
      end
    end
  end

  # Where an airing stands after `elapsed` seconds, by the length of its tracks.
  def rec locate(airing, index, elapsed) =
    if
      index >= list.length(airing.tracks)
    then
      {index=index, offset=0.}
    else
      item = list.nth(airing.tracks, index)
      length = max(0., null.default((item.play : float?), {item.duration}) - overlap)
      elapsed < length ? {index=index, offset=elapsed} : locate(airing, index + 1, elapsed - length)
    end
  end

  player_ref = ref(null)

  def remaining() =
    null.case(player_ref(), {0.}, fun (player) -> player.remaining())
  end

  # Whether a hard start would cut a track of the airing `current` that begins at `t` in its first
  # seconds. It is better not to play such a track.
  def cut_short(current, t) =
    margin = max(overlap, fade_time)
    list.exists(
      fun (airing) -> airing.hard and airing.id != current and airing.start <= t + margin and airing.finish > time(),
      airings()
    )
  end

  # The airing and index of the track after `place`, or `no_airing`.
  def following(place) =
    ends = time() + remaining()
    airing = airing_at(ends)
    if
      cut_short(place.airing, ends)
    then
      {airing=no_airing, index=0}
    elsif
      airing.id == place.airing
    then
      {airing=airing, index=place.index + 1}
    else
      {airing=airing, index=0}
    end
  end

  def on_air() =
    current = null.case(player_ref(), {null}, fun (player) -> player.current())
    null.map(fun (playing) -> track_place(request.metadata(playing)), current)
  end

  def next() =
    playing = on_air()
    place = null.case(playing, {taken()}, fun (p) -> {airing=p.airing, start=p.start, index=p.index})
    let {airing, index} = following(place)
    used_up = taken().airing == airing.id and taken().index >= list.length(airing.tracks)

    # With nothing on air, only `start` begins an airing.
    if
      starting() or airing.id == "" or used_up or (not null.defined(playing) and airing.id != place.airing)
    then
      null
    else
      prepared = prepare(null.get(player_ref()), airing, index, 0.)
      taken := {airing=airing.id, start=airing.start, index=prepared.index}
      prepared.request
    end
  end

  player = request.dynamic(id=label, available={remaining() < fetch_time}, retry_delay=0.5, next)
  player_ref := player

  tracks = metadata.map(scheduled_tags, player)
  tracks.on_track(
    synchronous=true,
    fun (m) ->
      begin
        heard := m["airing_id"]
        fade_end := 0.
      end
  )

  def fade_level() =
    fade_end() == 0. ? 1. : max(0., min(1., (fade_end() - time()) / fade_time))
  end

  # A track on air is mixed with an exact start. Its end alone can no longer be mixed, so it fades.
  def crossfade_level() =
    fade_tail() and not null.defined(player.current()) ? fade_level() : 1.
  end

  tracks =
    if
      overlap > 0.
    then
      amplify(crossfade_level, crossfade_tracks(tracks))
    else
      amplify(fade_level, tracks)
    end

  def stage(airing) =
    wanted = track_uri(airing, 0, 0.)
    if
      staged().wanted != wanted
    then
      null.case(staged().request, {()}, fun (unused) -> request.destroy(unused))
      staged := {wanted=wanted, ...prepare(player, airing, 0, 0.)}
    end
  end

  # Begins an airing now, in the middle when it started earlier.
  def start(airing) =
    elapsed = time() - airing.start
    let {index, offset} = elapsed < 2. ? {index=0, offset=0.} : locate(airing, 0, elapsed)
    prepared =
      if
        index < list.length(airing.tracks) and staged().wanted == track_uri(airing, index, offset)
      then
        {index=staged().index, request=staged().request}
      else
        prepare(player, airing, index, offset)
      end

    if index >= list.length(airing.tracks) then heard := airing.id end

    starting := true
    taken := {airing=airing.id, start=airing.start, index=prepared.index}
    if
      null.defined(prepared.request)
    then
      first = null.get(prepared.request)
      staged := {wanted="", index=0, request=null}
      player.set_queue([first])

      # The track on air can end by itself in the meantime.
      playing = on_air()
      playing_airing = null.case(playing, {airing.id}, fun (place) -> place.airing)
      in_tail = airing.hard and overlap > 0. and not null.defined(playing) and time() < tail_end()
      if
        playing_airing != airing.id or in_tail
      then
        tracks.skip()
      end
    else
      fade_end := 0.
    end
    starting := false
    log.important(label=label, "Airing #{airing.id} starts at track #{prepared.index + 1}")
  end

  # Returns to the track on air when the prepared one is no longer the next.
  def check_queue(changed) =
    playing = on_air()
    if
      null.defined(playing)
    then
      p = null.get(playing)
      place = {airing=p.airing, start=p.start, index=p.index}
      queue = player.queue()
      if
        queue == [] and changed
      then
        taken := place
      elsif
        list.length(queue) == 1 and remaining() > 2.
      then
        m = request.metadata(list.hd(queue))
        queued = track_place(m)
        airing = following(place).airing
        valid =
          airing.id == queued.airing
          and queued.index < list.length(airing.tracks)
          and m["initial_uri"] == track_uri(airing, queued.index, 0.)

        # A slow stream may not have picked up an airing that has just begun.
        begun = queued.airing != place.airing and queued.airing == airing_at(time()).id
        if
          not valid and not begun
        then
          log.important(label=label, "The next track changed")
          player.set_queue([])
          taken := place
        end
      end
    elsif
      changed and heard() != taken().airing
    then
      # Nothing of the airing played; the new list may have something.
      taken := {airing="", start=0., index=0}
    end
  end

  def tick() =
    changed =
      if
        time() >= next_check()
      then
        next_check := time() + playlist_check_interval
        load()
      else
        false
      end
    check_queue(changed)

    now = time()
    airing = airing_at(now)
    idle = not null.defined(on_air())
    tail_end := idle ? min(tail_end(), now + overlap) : now + remaining() + overlap
    if
      airing.id != ""
      and airing.id != taken().airing
      and airing.start >= taken().start
      and (airing.hard or (idle and not cut_short(airing.id, max(now, tail_end()))))
    then
      start(airing)
    end

    silent =
      taken().airing == airing.id
      and taken().index >= list.length(airing.tracks)
      and heard() != airing.id
    in_airing := airing.id != "" and not silent

    upcoming = list.find(default=no_airing, fun (airing) -> airing.start > now, airings())
    left = upcoming.start - now
    exact = upcoming.id != "" and (upcoming.hard or idle)
    if exact and left < staging_time then stage(upcoming) end

    if
      exact and left < fade_time + schedule_tick
    then
      fade_end := upcoming.start
      fade_tail := upcoming.hard
    elsif
      # The start was cancelled, or its tracks do not play.
      fade_end() > now or fade_end() < now - 1.
    then
      fade_end := 0.
    end

    upcoming.id == "" ? schedule_tick : max(0.001, min(schedule_tick, upcoming.start - time()))
  end

  def report_error(e) =
    log.severe(label=label, "#{e}")
    schedule_tick
  end

  # Known before the first frame, so a restart during an airing does not begin with the rotation.
  try
    ignore(load())
  catch e do
    log.severe(label=label, "#{e}")
  end
  in_airing := airing_at(time()).id != ""

  thread.run.recurrent(on_error=report_error, tick)
  {tracks=tracks, fade=fade_level, in_airing={in_airing()}}
end
