// Widths come from data attributes, because the page policy does not allow styles inside the HTML.
for (const item of document.querySelectorAll("[data-width]")) item.style.width = item.dataset.width + "%";
for (const item of document.querySelectorAll("[data-grow]")) item.style.flex = item.dataset.grow + " 1 0";

for (const form of document.querySelectorAll("form[data-ask]")) {
  form.addEventListener("submit", (event) => { if (!confirm(form.dataset.ask)) event.preventDefault(); });
}

// A form is sent once, also when someone clicks twice.
for (const form of document.querySelectorAll("form[method=post]")) {
  form.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    setTimeout(() => form.querySelectorAll("button").forEach((button) => (button.disabled = true)));
  });
}
addEventListener("pageshow", () => document.querySelectorAll("form button:disabled").forEach((button) => (button.disabled = false)));

// The question form shows only what its kind needs.
for (const kind of document.querySelectorAll("select[data-kind]")) {
  const show = () => {
    for (const part of kind.form.querySelectorAll("[data-for]")) part.hidden = part.dataset.for !== kind.value;
  };
  kind.addEventListener("change", show);
  show();
}

// Pages about something that is being made look again by themselves, unless someone is typing.
const wait = document.querySelector("[data-refresh]");
if (wait) {
  let typed = false;
  addEventListener("input", () => (typed = true));
  setInterval(() => { if (!typed && !document.hidden) location.reload(); }, wait.dataset.refresh * 1000);
}
