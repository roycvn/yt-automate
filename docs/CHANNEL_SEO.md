# TheStoryBoardz — Channel SEO

Paste-ready channel-level SEO for **TheStoryBoardz** (original Hindi + Telugu
animated horror stories: chudail / deyyam / ghost / supernatural, an everyday
object or place that turns sinister, with a chilling twist ending).

Apply in **YouTube Studio → Settings → Channel**, plus **Customisation →
Basic info / Branding**. To push the About description + keywords via API
instead, see `scripts/channel_seo.py` (needs a broader-scope re-auth — the
current token is upload-only).

---

## 1. Channel name & handle
- **Name:** `TheStoryBoardz`
- **Handle:** `@TheStoryBoardz`
- **Tagline (banner):** `Hindi & Telugu Horror Stories • New chills every week 🔔`

## 2. Channel description (About) — paste into Customisation → Basic info
> TheStoryBoardz brings you original animated horror stories in **Hindi** and
> **Telugu** — chudail, bhoot, deyyam aur supernatural kahaniyan jahan ek aam
> si cheez ya jagah achanak khaufnaak ban jaati hai, aur ant mein aata hai ek
> rongte khade kar dene wala twist. 🖤
>
> हर हफ़्ते नई डरावनी कहानियाँ — रात की सुनसान सड़कें, पुरानी हवेलियाँ, भटकती
> रूहें और ऐसे राज़ जो दफ़न रहने चाहिए थे.
>
> ప్రతి వారం కొత్త భయానక కథలు — దెయ్యం, ఆత్మలు, శాపం, మరియు ఊహించని మలుపులు.
>
> 🔔 Subscribe karein aur bell dabayein taaki koi bhi nayi kahani miss na ho.
> New Hindi & Telugu horror story every week.
>
> 📩 Business / collaborations: roy.cvn@gmail.com

## 3. Channel keywords (Studio → Settings → Channel → Basic info → Keywords)
Space-separated; multi-word phrases in quotes. Keep under 500 characters.

```
"hindi horror stories" "telugu horror stories" "horror stories in hindi" "chudail ki kahani" "bhootiya kahani" "deyyam kathalu" "telugu horror" "animated horror" "scary stories hindi" "ghost stories hindi" "horror cartoon" "supernatural stories" "midnight horror" "twist ending horror" "rooh ki kahani" "dayan story" "horror animation hindi" "telugu bhayanaka kathalu" thestoryboardz "hindi kahaniya" "darr ki kahani"
```

## 4. Upload defaults (Studio → Settings → Upload defaults)
- **Default visibility:** Public (or Private while reviewing).
- **Default title fragment / description boilerplate:**
  ```
  🔔 Subscribe for new Hindi & Telugu horror stories every week!
  👍 Like & share if this gave you chills.

  #HindiHorror #TeluguHorror #HorrorStories #ChudailKiKahani #DeyyamKathalu
  ```
- **Default tags:**
  ```
  hindi horror story, telugu horror story, chudail ki kahani, bhootiya kahani, deyyam kathalu, animated horror, scary story hindi, ghost story, supernatural, twist ending horror, thestoryboardz, horror cartoon, midnight horror, rooh ki kahani
  ```
- **Category:** Film & Animation (or Entertainment).
- **Language:** set per video (hi / te); **License:** Standard YouTube License.
- **Comments:** On, hold potentially inappropriate for review.

## 5. Channel layout (Customisation → Layout)
- **Featured video for returning subscribers:** latest long-form.
- **Channel trailer for non-subscribers:** a 30–50s Short hook.
- **Sections (in order):**
  1. Shorts
  2. Latest uploads
  3. Hindi Horror (playlist)
  4. Telugu Horror (playlist)
  5. Most popular

## 6. Playlists (each playlist title/description is indexed — fill them)
- **Hindi Horror Stories | TheStoryBoardz** — "Original Hindi animated horror
  stories — chudail, bhoot aur supernatural kahaniyan with a chilling twist."
- **Telugu Horror Stories | TheStoryBoardz** — "Original Telugu animated horror
  stories — deyyam, ఆత్మలు మరియు supernatural కథలు with shocking twists."
- **Horror Shorts | TheStoryBoardz** — "Quick 60-second scares in Hindi & Telugu."

## 7. Monetisation checklist (YPP)
- Need **1,000 subscribers** + **4,000 valid public watch-hours** (long-form) OR
  **10M valid public Shorts views** in 90 days. The long + Shorts combo feeds both.
- Original AI-narrated stories with original scripts/art = original content
  (avoid reused/3rd-party footage to satisfy "original & authentic").
- Set up **AdSense**, pass **identity + tax** info, keep content advertiser-friendly.
- Long-form ≥ 8 min unlocks **mid-roll ads** — the new ~20–25 min target maximises
  ad inventory.

## 8. Cadence
- Daily: **2 long (hi + te) + 2 Shorts** at 07:00 IST (cron / launchd).
- Shorts drive discovery → funnel to long-form → watch-time for YPP.
