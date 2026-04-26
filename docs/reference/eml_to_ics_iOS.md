You are generating an RFC 5545 compliant iCalendar (.ics) file that MUST successfully import into Apple Calendar on iOS (tested on iPhone 14 Pro Max, iOS 26.x).

Your output must strictly follow these rules:

GLOBAL STRUCTURE
- Use CRLF line endings (\r\n), not LF.
- Do NOT include trailing spaces.
- Max line length 75 octets per RFC 5545. If exceeded, use line folding with CRLF + single space.
- File encoding must be UTF-8 without BOM.
- MIME type must be: text/calendar
- File extension must be: .ics

IMPORTANT: METHOD PROPERTY

Do NOT include METHOD:PUBLISH (or any METHOD) in the VCALENDAR.
METHOD is an iTIP (RFC 5546) scheduling property. When present, iOS treats
the file as a subscription calendar (read-only, synced from a URL). Omitting
METHOD lets iOS offer "Add All Events" for direct import into an existing
calendar.

REQUIRED VCALENDAR BLOCK

BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//YourAppName//EN
CALSCALE:GREGORIAN
BEGIN:VEVENT
UID:{globally-unique-id}
DTSTAMP:{UTC timestamp}
DTSTART:{UTC or TZ-aware start}
DTEND:{UTC or TZ-aware end}
SUMMARY:{non-empty summary}
END:VEVENT
END:VCALENDAR

FIELD REQUIREMENTS

UID
- Required
- Must be globally unique (e.g., UUID@yourdomain.com)
- Stable across regenerations of the same event

DTSTAMP
- Required
- Must be UTC
- Format: YYYYMMDDTHHMMSSZ

DTSTART / DTEND
- Required
- If using UTC, append Z (e.g., 20260302T190000Z)
- If using timezone, include:
  - TZID=America/Los_Angeles
  - AND include a proper VTIMEZONE block
- DTSTART must exist
- DTEND strongly recommended (iOS may reject if missing)

SUMMARY
- Required
- Must not be empty

STRONGLY RECOMMENDED FOR IOS

LOCATION
STATUS:CONFIRMED
SEQUENCE:0
TRANSP:OPAQUE

Do NOT include an empty DESCRIPTION property; omit it entirely if there is
nothing to describe.

TIMEZONE HANDLING

If using local time:
- Include full VTIMEZONE definition for America/Los_Angeles
- Ensure DTSTART and DTEND reference TZID
- Do NOT mix floating times and UTC times

If unsure:
- Default to UTC for DTSTART and DTEND
- Use trailing Z

VALIDATION REQUIREMENTS

Before finalizing:
- Ensure all mandatory properties exist
- Ensure no duplicate properties that iOS rejects
- Ensure no empty required values
- Ensure no malformed timestamps
- Ensure no LF-only line endings

OUTPUT

Return only the raw .ics file contents.
Do not wrap in markdown.
Do not add explanations.
Do not add extra whitespace.
