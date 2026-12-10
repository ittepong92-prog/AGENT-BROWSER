const form = document.querySelector("#pair");
const status = document.querySelector("#status");
const stop = document.querySelector("#stop");
const start = form.querySelector("button");

function render(result) {
  status.textContent = result.error || (result.origin ? `กำลังแชร์ ${result.origin}` : "ยังไม่ได้แชร์แท็บ");
  form.hidden = !!result.origin;
  stop.hidden = !result.origin;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  start.disabled = true;
  try {
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    const code = document.querySelector("#code").value.replace(/[\s-]/g, "").toUpperCase();
    render(await chrome.runtime.sendMessage({type: "pair", code, tabId: tab?.id}));
  } catch (error) {
    render({error: error.message});
  } finally {
    start.disabled = false;
  }
});

stop.addEventListener("click", async () => {
  render(await chrome.runtime.sendMessage({type: "stop"}));
});

chrome.runtime.sendMessage({type: "status"}).then(render);
