#!/bin/sh
# Generates short demo tracks and a playlist for every channel, and four files of half an hour in
# MUSIC_DIR/demo that stand in for the tracks of the schedule. Needs ffmpeg.
# Usage: demo-music.sh CHANNELS_JSON MUSIC_DIR PLAYLISTS_DIR
# Playlists use /music, the path of MUSIC_DIR in the containers. Existing tracks are kept.
# DEMO_SECONDS is the length of new tracks of the channels, 60 by default.
set -eu

channels_file=$1
music_dir=$2
playlists_dir=$3

# make_track FILE BASE_FREQUENCY COLOR TITLE ARTIST ALBUM YEAR LABEL
# An empty COLOR makes a track without a cover.
make_track() {
  file=$1 base=$2 color=$3
  chord="0.12*sin(2*PI*$base*t)*(1+sin(2*PI*t/7))+0.08*sin(2*PI*$base*1.5*t)*(1+sin(2*PI*t/11))"
  left="$chord+0.05*sin(2*PI*$base*2*t)*exp(-3*mod(t\,0.5))"
  right="$chord+0.05*sin(2*PI*$base*3*t)*exp(-3*mod(t\,0.75))"

  set -- -metadata "title=$4" -metadata "artist=$5" -metadata "album=$6" -metadata "date=$7" -metadata "comment=$8"
  if [ -n "$color" ]; then
    ffmpeg -nostdin -v error -y -f lavfi -i "gradients=size=600x600:c0=$color:c1=black:nb_colors=2" \
      -frames:v 1 "$work_dir/cover.jpg"
    set -- -i "$work_dir/cover.jpg" -map 0:a -map 1:v -c:v copy -disposition:v attached_pic "$@"
  fi
  ffmpeg -nostdin -v error -y -f lavfi -i "aevalsrc=$left|$right:duration=${DEMO_SECONDS:-60}:sample_rate=44100" \
    "$@" -b:a 192k -id3v2_version 3 "$work_dir/track.mp3"
  # An interrupted run leaves no partial track.
  mv "$work_dir/track.mp3" "$file"
}

slugs=$(sed -n 's/.*"slug": *"\([a-z0-9-]*\)".*/\1/p' "$channels_file")
[ -n "$slugs" ] || { echo "No channels in $channels_file" >&2; exit 1; }

work_dir=$(mktemp -d)
trap 'rm -r "$work_dir"' EXIT
# dash and BusyBox skip the EXIT trap when a signal ends the shell.
trap 'exit 130' INT TERM

base=110
for slug in $slugs; do
  mkdir -p "$music_dir/$slug" "$playlists_dir"
  if [ ! -f "$music_dir/$slug/03.mp3" ]; then
    make_track "$music_dir/$slug/01.mp3" "$base" blue "Demo \"One\"" "Demo Artist" "Demo $slug" 1999 "Demo Label"
    make_track "$music_dir/$slug/02.mp3" "$((base * 5 / 4))" red "Демо «Два»" "Исполнитель" "Demo $slug" 2005 "Лейбл"
    make_track "$music_dir/$slug/03.mp3" "$((base * 3 / 2))" "" "Demo Without Cover" "Demo Artist" "" "" ""
  fi
  printf "/music/$slug/%s.mp3\n" 01 02 03 >"$playlists_dir/$slug.m3u8"
  base=$((base + 55))
done

mkdir -p "$music_dir/demo"
base=220
for name in 01 02 03 04; do
  if [ ! -f "$music_dir/demo/$name.mp3" ]; then
    make_track "$work_dir/loop.mp3" "$base" "" "Demo $name" "Demo Artist" "" "" ""
    ffmpeg -nostdin -v error -y -stream_loop -1 -i "$work_dir/loop.mp3" -t 1800 -c copy -id3v2_version 3 \
      "$work_dir/track.mp3"
    mv "$work_dir/track.mp3" "$music_dir/demo/$name.mp3"
  fi
  base=$((base + 44))
done
