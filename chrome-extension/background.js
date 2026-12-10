const relay = "https://agent-browser-chat-runtime.onrender.com";
const codePattern = /^[A-F0-9]{16}$/;
const privateSuffix = /(?:^|\.)(localhost|local|internal|test|invalid|onion|arpa)$/;
let shared = null;
let connecting = false;

function approvedURL(value) {
  const url = new URL(value);
  const host = url.hostname.replace(/\.$/, "");
  if (url.protocol !== "https:" || url.port || url.username || url.password ||
      !/^[a-z0-9.-]+\.[a-z][a-z0-9-]*$/.test(host) || privateSuffix.test(host) ||
      host === "accounts.google.com" || host === "login.microsoftonline.com" ||
      host === "login.live.com" || host === "appleid.apple.com" || host === "chatgpt.com") {
    throw new Error("ใช้แท็บ HTTPS ของเว็บไซต์หลังจากเข้าสู่ระบบแล้ว");
  }
  return url;
}

async function request(path, body, session, timeout = 20000) {
  const headers = {"content-type": "application/json"};
  if (session) {
    headers.authorization = `Bearer ${session.token}`;
    headers["x-agent-browser-session"] = session.id;
  }
  const response = await fetch(relay + "/desktop/" + path, {
    method: "POST", redirect: "error", headers,
    body: JSON.stringify(body), signal: AbortSignal.timeout(timeout),
  });
  if (response.status === 409) return null;
  if (!response.ok) throw new Error(path === "claim" && response.status === 401
    ? "รหัสจับคู่ไม่ถูกต้องหรือหมดอายุแล้ว" : "การเชื่อมต่อกับ Agent Browser สิ้นสุดลง");
  return response.json();
}

function command(session, method, params = {}) {
  if (shared !== session || performance.now() > session.deadline) {
    throw new Error("Desktop Chrome sharing stopped or the command expired.");
  }
  return chrome.debugger.sendCommand({tabId: session.tabId}, method, params);
}

async function newContext(session) {
  const {frameTree} = await command(session, "Page.getFrameTree");
  const {executionContextId} = await command(session, "Page.createIsolatedWorld", {
    frameId: frameTree.frame.id, worldName: "Agent Browser",
  });
  session.contextId = executionContextId;
}

async function evaluate(session, expression) {
  const response = await command(session, "Runtime.evaluate", {
    expression, contextId: session.contextId, returnByValue: true,
  });
  if (response.exceptionDetails || !response.result) throw new Error("The tab could not complete the command.");
  return response.result.value;
}

function pageState() {
  const sensitive = [
    "input[type=password]",
    "input[autocomplete~=one-time-code]",
    "input[autocomplete~=current-password]",
    "input[autocomplete~=new-password]",
    "input[autocomplete^=cc-]",
  ].join(",");
  return {
    origin: location.origin,
    url: location.origin + location.pathname,
    title: document.title.slice(0, 250),
    width: innerWidth,
    height: innerHeight,
    sensitive: !!document.querySelector(sensitive) || document.querySelector("iframe") !== null &&
      Array.from(document.querySelectorAll("iframe")).some(frame =>
        /(?:login|signin|oauth|accounts\.|payment|checkout)/i.test(frame.src) && frame.checkVisibility()),
  };
}

async function checkedPage(session) {
  const tab = await chrome.tabs.get(session.tabId);
  if (approvedURL(tab.url).origin !== session.origin) throw new Error("Shared tab left its approved website.");
  await newContext(session);
  const state = await evaluate(session, `(${pageState})()`);
  if (state.origin !== session.origin || state.sensitive) {
    throw new Error("Sign-in and payment screens require your control. Stop sharing this tab first.");
  }
  return state;
}

function visibleElements() {
  const elements = document.querySelectorAll(
    "a[href], button, input:not([type=hidden]), textarea, select, [role=button], [contenteditable=true]",
  );
  return Array.from(elements)
    .filter(element => element.checkVisibility({visibilityProperty: true}) && !element.disabled)
    .map(element => {
      const box = element.getBoundingClientRect();
      return {
        label: (element.getAttribute("aria-label") || element.labels?.[0]?.textContent ||
          element.getAttribute("placeholder") || element.textContent || "").trim().slice(0, 140),
        type: element.getAttribute("type") || element.tagName.toLowerCase(),
        x: Math.round(box.x + box.width / 2),
        y: Math.round(box.y + box.height / 2),
      };
    })
    .filter(({x, y}) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight)
    .slice(0, 50);
}

function textFieldAt(x, y) {
  const node = document.elementFromPoint(x, y);
  return !!node && !node.disabled && !node.readOnly &&
    (node.matches("textarea, input:not([type]), input[type=text], input[type=search], input[type=email], input[type=url], input[type=tel], input[type=number]") ||
      node.isContentEditable) && !/(password|otp|secret|card.?number)/i.test(node.name || "");
}

async function perform(session, data) {
  const state = await checkedPage(session);
  const {action, x, y} = data;
  if (action === "chrome_read") {
    const content = await evaluate(session, `(() => {
      const text = document.body?.innerText || "";
      return {text: text.slice(0, 12000), truncated: text.length > 12000};
    })()`);
    return {url: state.url, title: state.title, ...content};
  }
  if (action === "get_elements") {
    return {url: state.url, viewport: {width: state.width, height: state.height},
      elements: await evaluate(session, `(${visibleElements})()`)};
  }
  if (action === "navigate") {
    const url = approvedURL(data.url);
    if (url.origin !== session.origin) throw new Error("Open the other website in Chrome and share that tab yourself.");
    const result = await command(session, "Page.navigate", {url: url.href});
    if (result.errorText || result.isDownload) throw new Error("Chrome did not open the requested page.");
    return {navigation_started: true, requested_url: url.origin + url.pathname};
  }
  if (action === "screenshot") {
    const result = await command(session, "Page.captureScreenshot", {
      format: "jpeg", quality: 50, fromSurface: true,
    });
    await checkedPage(session);
    if (result.data.length > 730000) throw new Error("The image is too large. Reduce the Chrome window size.");
    return {url: state.url, image: result.data};
  }
  if (action === "scroll") {
    if (!Number.isInteger(data.delta) || Math.abs(data.delta) > 1800) throw new Error("Invalid scroll distance.");
    const scroll_y = await evaluate(session, `(() => { scrollBy(0, ${data.delta}); return scrollY; })()`);
    return {url: state.url, scroll_y};
  }
  if (action !== "click" && action !== "type") throw new Error("Unsupported Chrome command.");
  if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 || x >= state.width || y >= state.height) {
    throw new Error("Select coordinates from a fresh view of the shared tab.");
  }
  if (action === "type") {
    if (typeof data.text !== "string" || data.text.length > 2000 ||
        !await evaluate(session, `(${textFieldAt})(${x}, ${y})`)) {
      throw new Error("Choose a regular, editable text field in the shared tab.");
    }
  }
  const localTarget = await evaluate(session, `(() => {
    const element = document.elementFromPoint(${x}, ${y});
    return !!element && !element.closest("iframe,frame,object,embed");
  })()`);
  if (!localTarget) throw new Error("Choose an element on the shared page itself.");
  for (const type of ["mousePressed", "mouseReleased"]) {
    await command(session, "Input.dispatchMouseEvent", {type, x, y, button: "left", clickCount: 1});
  }
  if (action === "click") return {url: state.url, clicked: true};
  await checkedPage(session);
  const focused = await evaluate(session, `document.activeElement === document.elementFromPoint(${x},${y}) ||
    (document.activeElement?.isContentEditable && document.activeElement.contains(document.elementFromPoint(${x},${y})))`);
  if (!focused) throw new Error("The text field did not retain focus.");
  await command(session, "Input.insertText", {text: data.text});
  if (data.submit === true) {
    await checkedPage(session);
    for (const type of ["keyDown", "keyUp"]) {
      await command(session, "Input.dispatchKeyEvent", {type, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13});
    }
  }
  return {url: state.url, typed: true, submitted: data.submit === true};
}

async function stop(session) {
  if (shared !== session) return;
  shared = null;
  await chrome.action.setBadgeText({text: ""});
  await chrome.debugger.detach({tabId: session.tabId}).catch(() => {});
  if (session.token) await request("disconnect", {}, session, 5000).catch(() => {});
}

async function poll(session) {
  try {
    while (shared === session) {
      const next = await request("poll", {}, session);
      if (shared !== session || !next?.data) continue;
      session.deadline = performance.now() + next.remaining_ms - 200;
      let result;
      try {
        result = await perform(session, next.data);
      } catch (error) {
        result = {error: error.message.slice(0, 240)};
      }
      if (shared === session) {
        await request("complete", {command_id: next.command_id, result}, session, 6000);
      }
    }
  } catch (error) {
    await stop(session);
  }
}

async function start({tabId, code}) {
  if (connecting || shared) throw new Error("หยุดแชร์แท็บเดิมก่อนเริ่มใหม่");
  if (!codePattern.test(code)) throw new Error("กรอกรหัสจับคู่ที่แสดงใน ChatGPT");
  connecting = true;
  let session;
  try {
    const tab = await chrome.tabs.get(tabId);
    const origin = approvedURL(tab.url).origin;
    await chrome.debugger.attach({tabId}, "1.3");
    session = {tabId, origin, deadline: Infinity};
    shared = session;
    await checkedPage(session);
    const pair = await request("claim", {code}, null, 25000);
    session.id = pair.session_id;
    session.token = pair.device_token;
    if (shared !== session) {
      await request("disconnect", {}, session, 5000).catch(() => {});
      throw new Error("หยุดแชร์แท็บแล้ว");
    }
    await chrome.action.setBadgeText({text: "ON"});
    void poll(session);
    return {origin};
  } catch (error) {
    if (session) await stop(session);
    throw error;
  } finally {
    connecting = false;
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id || sender.url !== chrome.runtime.getURL("popup.html")) return;
  if (message.type === "status") {
    sendResponse({origin: shared?.origin});
    return;
  }
  const result = message.type === "pair" ? start(message) :
    message.type === "stop" && shared ? stop(shared).then(() => ({})) : Promise.resolve({});
  result.then(sendResponse, error => sendResponse({error: error.message}));
  return true;
});

chrome.debugger.onDetach.addListener(source => {
  if (source.tabId === shared?.tabId) void stop(shared);
});

chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (tabId !== shared?.tabId || !change.url) return;
  try {
    if (approvedURL(change.url).origin === shared.origin) return;
  } catch {}
  void stop(shared);
});
