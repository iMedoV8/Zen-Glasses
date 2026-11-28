"""Live demo app.   Run:  uv run streamlit run app/app.py

Tabs:
  1. Which one is mine?   photo of lookalike objects -> trained model vs. untrained model
  2. Where did I leave it? video -> last confident sighting of an object
  3. Watch it learn       training animation + results table
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import streamlit as st

from zen_glasses.common import embed_images, load_config, object_scores, set_seed
from zen_glasses.memory.last_seen import last_seen
from zen_glasses.models.backbones import build_backbone
from zen_glasses.perception.detect import square_crop
from zen_glasses.perception.video_memory import Memory

st.set_page_config(page_title="Find My Stuff", page_icon="🔎", layout="wide")
CONFIG = st.sidebar.text_input("Config file", st.query_params.get("config", "configs/prototype.yaml"))
cfg = load_config(CONFIG)
names = {o["id"]: o["name"] for o in cfg["objects"]}
run_dir = Path(cfg["run_dir"])


@st.cache_resource(show_spinner="Loading models...")
def get_memory(config_path: str):
    return Memory(load_config(config_path))


@st.cache_resource(show_spinner="Loading the untrained baseline...")
def get_baseline(config_path: str):
    c = load_config(config_path)
    mem = get_memory(config_path)
    g = np.load(Path(c["run_dir"]) / "gallery_frozen.npz")
    if not c["backbone"]["pretrained"]:
        set_seed(c["training"]["seed"])
    model = build_backbone(image_size=c["image_size"], **c["backbone"]).to(mem.device).eval()
    return model, g["emb"], list(g["labels"])


def baseline_identify(crops):
    model, gallery, labels = get_baseline(CONFIG)
    mem = get_memory(CONFIG)
    emb = embed_images(model, crops, cfg["image_size"], mem.device)
    scores = object_scores(emb, gallery, labels, mem.object_ids)
    return [mem.object_ids[int(i)] for i in scores.argmax(1)]


def draw(frame_bgr, boxes_labels, highlight=None):
    img = frame_bgr.copy()
    s = max(img.shape[:2]) / 1000  # keep boxes and text proportional to the photo size
    for box, label, oid in boxes_labels:
        x1, y1, x2, y2 = map(int, box)
        color = (40, 200, 40) if highlight and oid == highlight else (230, 160, 30)
        thick = max(1, round((6 if highlight and oid == highlight else 3) * s))
        cv2.rectangle(img, (x1, y1), (x2, y2), color, thick)
        cv2.putText(
            img,
            label,
            (x1 + 4, max(int(30 * s), y1 - int(8 * s))),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9 * s,
            color,
            max(1, round(2 * s)),
            cv2.LINE_AA,
        )
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


if not (run_dir / "best.pt").exists():
    st.error(
        f"No trained model in {run_dir}. Run `uv run python -m zen_glasses.train --config {CONFIG}` first."
    )
    st.stop()

st.title("🔎 Find My Stuff")
st.caption("An AI that tells lookalike belongings apart — and remembers where it last saw them.")
tab1, tab2, tab3 = st.tabs(["Which one is mine?", "Where did I leave it?", "Watch it learn"])

# ---------------- Tab 1: shell game ----------------
with tab1:
    st.subheader("The shell game")
    st.write("Shuffle the lookalike objects, take one photo, and ask the AI which one is yours.")
    col_in, col_opts = st.columns([2, 1])
    with col_opts:
        target = st.selectbox(
            "Which object are you looking for?",
            ["(show all)"] + list(names),
            format_func=lambda k: names.get(k, k),
        )
        single = st.checkbox("Photo shows just one object (skip detection)")
    with col_in:
        shot = st.camera_input("Take a photo") or st.file_uploader(
            "...or upload one", type=["jpg", "jpeg", "png"]
        )

    if shot is not None:
        frame = cv2.imdecode(np.frombuffer(shot.getvalue(), np.uint8), cv2.IMREAD_COLOR)
        mem = get_memory(CONFIG)
        if single:
            h, w = frame.shape[:2]
            crop = square_crop(frame, None)
            r = mem.identify([crop])[0]
            hits = [{"box": (0, 0, w, h), "crop": crop, **r}]
        else:
            hits = mem.find_in_frame(frame)
        if not hits:
            st.warning("The detector found no objects. Try the 'just one object' option or better lighting.")
        else:
            base = baseline_identify([h["crop"] for h in hits])
            hl = None if target == "(show all)" else target
            ours = [
                (
                    h["box"],
                    f"{names[h['object_id']]} {h['score']:.2f}" + ("" if h["confident"] else " ?"),
                    h["object_id"],
                )
                for h in hits
            ]
            theirs = [(h["box"], names[b], b) for h, b in zip(hits, base, strict=False)]
            c1, c2 = st.columns(2)
            label = "pretrained" if cfg["backbone"]["pretrained"] else "stand-in (random weights)"
            c1.markdown(f"**Untrained AI** ({label})")
            c1.image(draw(frame, theirs, hl), width="stretch")
            c1.markdown("Says: " + ", ".join(f"**{names[b]}**" for b in base))
            c2.markdown("**Our trained AI**")
            c2.image(draw(frame, ours, hl), width="stretch")
            c2.markdown(
                "Says: "
                + ", ".join(
                    f"**{names[h['object_id']]}**"
                    if h["confident"]
                    else f"**{names[h['object_id']]}?** (not sure)"
                    for h in hits
                )
            )
            if hl:
                found = [h for h in hits if h["object_id"] == hl and h["confident"]]
                if found:
                    st.success(
                        f"That's {names[hl]} (highlighted in green). "
                        f"Confidence score {found[0]['score']:.2f}."
                    )
                else:
                    st.info(f"Not confidently found: I don't see {names[hl]} in this photo.")
            with st.expander("Scores for each detected object"):
                st.dataframe(
                    pd.DataFrame([{names[k]: round(v, 3) for k, v in h["all_scores"].items()} for h in hits])
                )

# ---------------- Tab 2: last seen ----------------
with tab2:
    st.subheader("Where did I leave it?")
    st.write("Upload a short walk-through video. The AI remembers every object it clearly saw.")
    video = st.file_uploader("Walk-through video", type=["mp4", "mov", "m4v"], key="video")
    fps = st.slider("Frames to check per second", 1, 5, 2)
    if video is not None:
        key = (video.name, video.size, fps)
        if st.session_state.get("video_key") != key:
            upload = tempfile.NamedTemporaryFile(suffix=Path(video.name).suffix, delete=False)
            try:
                with upload:
                    upload.write(video.getvalue())
                bar = st.progress(0.0, "Watching the video...")
                st.session_state["sightings"] = get_memory(CONFIG).index_video(upload.name, fps, bar.progress)
                st.session_state["video_key"] = key
                bar.empty()
            finally:
                Path(upload.name).unlink(missing_ok=True)
        sightings = st.session_state["sightings"]
        st.caption(f"{len(sightings)} confident sightings found.")
        ask = st.selectbox("Where did I last see...", list(names), format_func=lambda k: names[k], key="ask")
        hit = last_seen(sightings, ask)
        if hit is None:
            st.info(f"Not confidently found: {names[ask]} was never clearly seen in this video.")
        else:
            m, s = divmod(hit["time"], 60)
            st.success(
                f"{names[ask]} was last seen at **{int(m):02d}:{s:04.1f}** (score {hit['score']:.2f}). "
                "That's the last time I saw it, not necessarily where it is now."
            )
            st.image(draw(hit["frame"], [(hit["box"], names[ask], ask)], ask), width="stretch")
        if sightings:
            timeline = pd.DataFrame(
                [
                    {
                        "time (s)": round(s["time"], 1),
                        "object": names[s["object_id"]],
                        "score": round(s["score"], 2),
                    }
                    for s in sightings
                ]
            )
            with st.expander("All sightings"):
                st.dataframe(timeline, width="stretch")

# ---------------- Tab 3: watch it learn ----------------
with tab3:
    st.subheader("Watch it learn")
    gif, mp4 = run_dir / "watch_it_learn.gif", run_dir / "watch_it_learn.mp4"
    figure, separation = run_dir / "watch_it_learn_figure.png", run_dir / "separation.csv"
    if mp4.exists():
        st.video(str(mp4))
    elif gif.exists():
        st.image(str(gif), width="stretch")
    if figure.exists():
        st.image(str(figure), caption="Before and after training", width="stretch")
    if separation.exists():
        table = pd.read_csv(separation)
        if not table.empty:
            st.markdown(
                "**How far apart the lookalikes are** (same item vs different items; a bigger gap is better)"
            )
            st.line_chart(table.pivot(index="epoch", columns="group", values="gap"))
    if not gif.exists():
        st.info(
            f"Run `uv run python -m zen_glasses.train.animation --config {CONFIG}` to create the animation."
        )
    summary = run_dir / "summary.csv"
    if summary.exists():
        st.markdown("**Evaluation results**")
        st.dataframe(pd.read_csv(summary).round(3), width="stretch")
    log = run_dir / "log.csv"
    if log.exists():
        st.line_chart(pd.read_csv(log).set_index("epoch")[["val_recall_at_1"]])
