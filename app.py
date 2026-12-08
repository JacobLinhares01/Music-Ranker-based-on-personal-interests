"""Interest Based Music Ranker - CISC 121
Ranks songs by a personal "interest score" using a hand-written Merge Sort
and animates every split / compare / merge step in a Gradio UI."""
import html, os, random, time
import gradio as gr

GENRES = ["Pop", "Rock", "Hip-Hop", "Jazz", "Classical", "Electronic", "Country", "R&B"]
MAX_SONGS = 30
SAMPLE = """Blinding Lights, The Weeknd, Pop, 8, 9
Bohemian Rhapsody, Queen, Rock, 6, 10
Lose Yourself, Eminem, Hip-Hop, 9, 8
Take Five, Dave Brubeck, Jazz, 3, 7
Clair de Lune, Debussy, Classical, 1, 8
Strobe, deadmau5, Electronic, 7, 7
Jolene, Dolly Parton, Country, 4, 6
Redbone, Childish Gambino, R&B, 4, 9
Levitating, Dua Lipa, Pop, 8, 7
Smells Like Teen Spirit, Nirvana, Rock, 9, 8"""

# ---------- Input handling ----------
def parse_songs(text):
    """Parse 'title, artist, genre, energy, rating' lines. Returns (songs, errors)."""
    songs, errors = [], []
    genre_map = {g.lower(): g for g in GENRES}
    for n, line in enumerate((text or "").splitlines(), 1):
        if not line.strip():
            continue
        p = [x.strip() for x in line.split(",")]
        if len(p) != 5 or not all(p):
            errors.append(f"Line {n}: expected 5 comma-separated values (title, artist, genre, energy, rating).")
            continue
        title, artist, genre, energy, rating = p
        if genre.lower() not in genre_map:
            errors.append(f"Line {n}: genre '{genre}' must be one of {', '.join(GENRES)}.")
            continue
        try:
            e, r = float(energy), float(rating)
        except ValueError:
            errors.append(f"Line {n}: energy and rating must be numbers.")
            continue
        if not (1 <= e <= 10 and 1 <= r <= 10):
            errors.append(f"Line {n}: energy and rating must be between 1 and 10.")
            continue
        songs.append({"title": title, "artist": artist, "genre": genre_map[genre.lower()],
                      "energy": e, "rating": r})
    if len(songs) > MAX_SONGS:
        errors.append(f"Too many songs ({len(songs)}). Max is {MAX_SONGS} so the animation stays readable.")
    return songs, errors

def interest_score(song, interests, target_energy):
    """0-10 score: 50% genre interest, 30% energy match, 20% personal rating."""
    energy_match = 10 - abs(song["energy"] - target_energy)
    return round(0.5 * interests[song["genre"]] + 0.3 * energy_match + 0.2 * song["rating"], 2)

# ---------- Merge Sort (written by hand, descending, stable) ----------
ROLE_COLOR = {"idle": "#9ca3af", "left": "#3b82f6", "right": "#f59e0b", "merged": "#22c55e"}

def add_step(steps, items, roles, cmp, msg, stats):
    """Record one animation frame: (label, score, role, being_compared) per row."""
    rows = [(f"{s['title']} - {s['artist']}", s["score"], roles.get(i, "idle"), i in cmp)
            for i, s in enumerate(items)]
    steps.append({"rows": rows, "msg": msg, "comparisons": stats["comparisons"]})

def merge(items, lo, mid, hi, steps, stats):
    left, right = items[lo:mid], items[mid:hi]   # copies of the two sorted halves
    merged, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        stats["comparisons"] += 1
        # Frame shows: finished part (green), what's left of each half, and the 2 items compared
        cur = items[:lo] + merged + left[i:] + right[j:] + items[hi:]
        pos_l = lo + len(merged); pos_r = pos_l + len(left) - i
        roles = {k: ("merged" if k < pos_l else "left" if k < pos_r else "right") for k in range(lo, hi)}
        add_step(steps, cur, roles, {pos_l, pos_r},
                 f"Compare {left[i]['score']} vs {right[j]['score']}: higher score goes next (ties keep original order).", stats)
        if left[i]["score"] >= right[j]["score"]:   # >= keeps the sort stable
            merged.append(left[i]); i += 1
        else:
            merged.append(right[j]); j += 1
    merged += left[i:] + right[j:]                  # one half is empty: copy the rest
    items[lo:hi] = merged
    roles = {k: "merged" for k in range(lo, hi)}
    add_step(steps, items, roles, set(), f"Merged positions {lo+1}-{hi} into sorted order.", stats)

def merge_sort(items, lo, hi, steps, stats):
    """Sort items[lo:hi] in place by score, highest first."""
    if hi - lo <= 1:                                # base case: 0 or 1 item is already sorted
        return
    mid = (lo + hi) // 2
    roles = {k: ("left" if k < mid else "right") for k in range(lo, hi)}
    add_step(steps, items, roles, set(), f"Split positions {lo+1}-{hi} into two halves.", stats)
    merge_sort(items, lo, mid, steps, stats)
    merge_sort(items, mid, hi, steps, stats)
    merge(items, lo, mid, hi, steps, stats)

# ---------- Rendering ----------
LEGEND = ("<div style='font-size:13px;margin-bottom:6px'>"
          + " ".join(f"<span style='background:{c};color:#fff;padding:1px 8px;border-radius:3px'>{t}</span>"
                     for t, c in [("left half", "#3b82f6"), ("right half", "#f59e0b"),
                                  ("merged / sorted", "#22c55e"), ("not in play", "#9ca3af")])
          + " <span style='border:2px solid #ef4444;padding:0 6px;border-radius:3px'>being compared</span></div>")

def render(step, idx, total):
    rows = ""
    for label, score, role, cmp in step["rows"]:
        outline = "outline:2px solid #ef4444;" if cmp else ""
        rows += (f"<div style='display:flex;align-items:center;margin:2px 0;font-size:13px'>"
                 f"<div style='width:260px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis'>{html.escape(label)}</div>"
                 f"<div style='background:{ROLE_COLOR[role]};width:{max(score*8, 2)}%;height:18px;border-radius:3px;{outline}'></div>"
                 f"<span style='margin-left:6px'>{score}</span></div>")
    return (f"{LEGEND}<b>Step {idx+1}/{total}</b> &nbsp; Comparisons so far: {step['comparisons']}<br>"
            f"<i>{html.escape(step['msg'])}</i><div style='margin-top:8px'>{rows}</div>")

# ---------- Gradio callbacks ----------
def rank(text, top_n, target_energy, speed, *interest_values):
    songs, errors = parse_songs(text)
    if not songs and not errors:
        errors.append("Please enter at least 2 songs (or click 'Load sample songs').")
    elif len(songs) < 2 and not errors:
        errors.append("Enter at least 2 songs so there is something to sort.")
    if errors:
        yield "", gr.update(), [], "**Please fix:**\n\n" + "\n".join(f"- {e}" for e in errors), []
        return
    interests = dict(zip(GENRES, interest_values))
    for s in songs:
        s["score"] = interest_score(s, interests, target_energy)
    items, steps, stats = list(songs), [], {"comparisons": 0}
    add_step(steps, items, {}, set(), "Unsorted list with computed interest scores.", stats)
    merge_sort(items, 0, len(items), steps, stats)
    add_step(steps, items, {k: "merged" for k in range(len(items))}, set(), "Done! Highest interest first.", stats)
    table = [[r + 1, s["title"], s["artist"], s["genre"], s["score"]] for r, s in enumerate(items)]
    n = min(int(top_n), len(items))
    summary = (f"### Your top {n}\n" + "\n".join(f"{r+1}. **{s['title']}** - {s['artist']} ({s['score']})"
               for r, s in enumerate(items[:n]))
               + f"\n\nMerge sort used **{stats['comparisons']} comparisons** on {len(items)} songs. "
               "Score = 50% genre interest + 30% energy match + 20% your rating.")
    for k, st in enumerate(steps):
        yield render(st, k, len(steps)), gr.update(maximum=len(steps)-1, value=k), table, summary, steps
        time.sleep(speed)

def scrub(k, steps):
    return render(steps[int(k)], int(k), len(steps)) if steps else ""

def add_random(text):
    t = random.choice(["Midnight", "Sunrise", "Echoes", "Neon", "Wanderer", "Static", "Velvet"]) + " " + \
        random.choice(["Dreams", "Road", "Heart", "Waves", "Fire", "Rain"])
    line = f"{t}, Artist {random.randint(1,99)}, {random.choice(GENRES)}, {random.randint(1,10)}, {random.randint(1,10)}"
    return (text.rstrip() + "\n" if text.strip() else "") + line

with gr.Blocks(title="Interest Based Music Ranker") as demo:
    gr.Markdown("# Interest Based Music Ranker (Merge Sort)\n"
                "1. Enter songs as `title, artist, genre, energy(1-10), rating(1-10)` - one per line.\n"
                "2. Tell us what you like. 3. Click **Rank & Animate** and watch merge sort build your playlist.")
    songs_in = gr.Textbox(label="Songs", lines=8, value=SAMPLE)
    with gr.Row():
        gr.Button("Load sample songs").click(lambda: SAMPLE, outputs=songs_in)
        gr.Button("Add random song").click(add_random, songs_in, songs_in)
    with gr.Accordion("Your interests", open=True):
        sliders = [gr.Slider(0, 10, value=5, step=1, label=f"{g} interest") for g in GENRES]
        energy = gr.Slider(1, 10, value=6, step=1, label="Preferred energy (1 calm - 10 intense)")
        top_n = gr.Slider(1, 10, value=5, step=1, label="Show top N")
        speed = gr.Slider(0.05, 1.5, value=0.4, step=0.05, label="Seconds per step")
    go = gr.Button("Rank & Animate", variant="primary")
    summary = gr.Markdown()
    view = gr.HTML(label="Merge sort simulation")
    step_slider = gr.Slider(0, 1, value=0, step=1, label="Scrub through steps (after run)")
    table = gr.Dataframe(headers=["Rank", "Title", "Artist", "Genre", "Score"], label="Full ranking")
    state = gr.State([])
    go.click(rank, [songs_in, top_n, energy, speed, *sliders], [view, step_slider, table, summary, state])
    step_slider.input(scrub, [step_slider, state], view)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", 7860)))
