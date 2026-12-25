# Shows the station name for sound that has no file.
def untitled(s) =
  metadata.map(insert_missing=true, fun (_) -> [("title", "uyeradio")], s)
end

# A quiet synthesized chord. It needs no file, so it is always available.
def fallback_tone() =
  def voice(frequency, period) =
    amplify({0.02 * (1.5 + sin(2. * 3.14159 * time() / period))}, sine(frequency))
  end

  # `add` keeps the metadata of its first source only.
  add(normalize=false, [untitled(voice(110., 17.)), voice(164.81, 23.), voice(220., 29.), voice(277.18, 37.)])
end

# `noise` is full scale.
def white_noise() =
  untitled(amplify(0.05, noise()))
end
