// Reports which seconds of a video were really played. The server decides what counts.
for (const box of document.querySelectorAll("[data-watch]")) {
  const video = box.querySelector("video");
  const line = box.querySelector(".seen");
  const words = box.querySelector("[data-percent]");
  const length = Number(box.dataset.seconds);
  let from = null;

  function draw(ranges, percent) {
    line.replaceChildren(...ranges.map(([start, end]) => {
      const part = document.createElement("i");
      part.style.left = (100 * start) / length + "%";
      part.style.width = (100 * (end - start)) / length + "%";
      return part;
    }));
    words.textContent = percent >= 100 ? "Finished" : percent + "% seen";
  }
  draw(JSON.parse(box.dataset.ranges), Number(box.dataset.percentNow));

  async function report(end) {
    if (from === null || end <= from) return;
    const body = JSON.stringify({ from, to: end });
    from = end;
    try {
      const answer = await fetch(box.dataset.watch, {
        method: "POST", body, keepalive: true,
        headers: { "Content-Type": "application/json", "X-CSRFToken": box.dataset.token },
      });
      if (!answer.ok) throw new Error(answer.status);
      const data = await answer.json();
      draw(data.ranges, data.percent);
      box.querySelector("[data-offline]").hidden = true;
    } catch {
      box.querySelector("[data-offline]").hidden = false;
    }
  }

  let last = 0;
  video.addEventListener("playing", () => { if (from === null) from = last = video.currentTime; });
  video.addEventListener("timeupdate", () => {
    if (video.seeking || from === null) return;
    last = video.currentTime;
    if (last - from >= Number(box.dataset.every) * video.playbackRate) report(last);
  });
  video.addEventListener("seeking", () => { report(last); from = null; });
  video.addEventListener("seeked", () => { if (!video.paused) from = last = video.currentTime; });
  video.addEventListener("pause", () => { report(video.ended ? length : last); from = null; });
  video.addEventListener("ratechange", () => { if (video.playbackRate > 2) video.playbackRate = 2; });
  addEventListener("pagehide", () => report(last));
  const resume = Number(box.dataset.resume);
  if (resume) video.addEventListener("loadedmetadata", () => { video.currentTime = resume; }, { once: true });
}
