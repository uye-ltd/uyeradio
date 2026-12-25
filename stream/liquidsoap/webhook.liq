# Returns a track callback that reports the current track now and at every report interval.
# One thread per channel sends the reports, so they stay in order and never block the stream.
def track_reporter(slug) =
  label = "#{slug}.webhook"
  report = ref(null)
  next_report = ref(0.)

  def send() =
    if
      null.defined(report()) and time() >= next_report()
    then
      next_report := time() + report_interval
      response =
        http.post(
          data=null.get(report()),
          headers=[("Authorization", "Bearer #{webhook_secret}"), ("Content-Type", "application/json")],
          redirect=false,
          timeout=5.,
          webhook_url
        )
      if
        response.status_code != 204
      then
        log.severe(label=label, "Track report failed: #{response.status_code} #{response.status_message}")
      end
    end
  end

  run_every(fast=false, label=label, 0.25, send)

  def if_scheduled(value) =
    value == "" ? null : null(value)
  end

  # The fallback and the noise have no file and stop the reports.
  def report_track(m) =
    report :=
      if
        m["filename"] == ""
      then
        null
      else
        json.stringify(
          compact=true,
          {
            channel=slug,
            path=m["filename"],
            started_at=time(),
            title=m["title"],
            artist=m["artist"],
            album=m["album"],
            year=m["year"],
            label=m["comment"],
            airing_id=if_scheduled(m["airing_id"]),
            track_key=if_scheduled(m["track_key"])
          }
        )
      end
    next_report := 0.
  end

  report_track
end
