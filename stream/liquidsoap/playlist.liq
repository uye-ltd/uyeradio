# Returns the absolute paths in a playlist, or nothing when the file is missing.
# Other lines are ignored, so a playlist cannot use Liquidsoap protocols.
def read_playlist(playlist_path) =
  if
    file.exists(playlist_path)
  then
    lines = r/\r?\n/.split(file.contents(playlist_path))
    list.filter(fun (line) -> string.contains(prefix="/", line), lines)
  else
    []
  end
end

# Changes when the file is replaced, appears or disappears.
def file_version(name) =
  file.exists(name) ? (file.mtime(name), file.size(name)) : (0., 0)
end

# Plays the playlist of a channel, shuffled anew each round. The file is polled because
# `reload_mode="watch"` needs an existing file and inotify events, and stops after ten failed loads.
def watched_playlist(slug) =
  playlist_path = "#{playlists_dir}/#{slug}.m3u8"
  loaded = ref(file_version(playlist_path))
  tracks = playlist.list(id="#{slug}.playlist", mode="randomize", read_playlist(playlist_path))

  def check() =
    current = file_version(playlist_path)
    if
      current != loaded()
    then
      files = read_playlist(playlist_path)
      loaded := current
      log.important(label="#{slug}.playlist", "Playlist changed: #{list.length(files)} tracks")
      tracks.reload(files)
    end
  end

  run_every(label="#{slug}.playlist", playlist_check_interval, check)
  tracks
end
