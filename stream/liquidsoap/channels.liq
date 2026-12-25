# The channel list: the one that the server generates, or the mounted default until there is one.

generated_channels_file = "#{playlists_dir}/channels.json"
default_channels_file = "/etc/uyeradio/channels.json"

# Sorted, so the order in the file does not matter. Fields that do not concern the stream are ignored.
def read_channels(name) =
  let json.parse ({channels} : {channels: [{slug: string, crossfade: bool}]}) = file.contents(name)
  list.sort(fun (a, b) -> a.slug < b.slug ? -1 : 1, channels)
end

# Returns nothing when the file is missing or cannot be used.
def generated_channels() =
  if
    file.exists(generated_channels_file)
  then
    try
      read_channels(generated_channels_file)
    catch e do
      log.severe(label="channels", "#{e}")
      []
    end
  else
    []
  end
end

def initial_channels() =
  generated = generated_channels()
  generated == [] ? read_channels(default_channels_file) : generated
end

# Channels are built once, so a new list needs a new process. It replaces this one inside the
# container, whatever the restart policy.
def restart_on_change(channels) =
  loaded = ref((0., 0))

  def check() =
    current = file_version(generated_channels_file)
    if
      current != loaded()
    then
      loaded := current
      generated = generated_channels()
      if
        generated != [] and generated != channels
      then
        log.important(label="channels", "The channel list changed: restarting")
        restart()
      end
    end
  end

  run_every(label="channels", playlist_check_interval, check)
end
