# Restores CP1251 text stored in ID3 frames that declare ISO-8859-1. Such text decodes to
# characters up to U+00FF with long runs of accented letters, which Western text does not have.
# The patterns match UTF-8 bytes.
def fix_encoding(text) =
  if
    r/(\xC3[\x80-\xBF]){3}/.test(text) and not r/[\xC4-\xFF]/.test(text)
  then
    string.recode(in_enc="CP1251", string.recode(in_enc="UTF-8", out_enc="ISO-8859-1", text))
  else
    text
  end
end

# Fixes encodings and fills `year` from `date`.
def clean_tags(m) =
  date = m["year"] == "" ? m["date"] : m["year"]
  year = r/^\d{4}/.test(date) ? string.sub(date, start=0, length=4) : ""
  [
    ("year", year),
    ...list.map(fun (name) -> (name, fix_encoding(m[name])), ["title", "artist", "album", "comment"])
  ]
end
