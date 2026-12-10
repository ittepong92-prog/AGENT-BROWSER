# Agent Browser for desktop Chrome

Share one tab from your existing desktop Chrome profile with the private Agent Browser app in ChatGPT. Other Chrome extensions can be installed through Chrome as usual. Only the user can start or stop sharing in Chrome. Login and browser extensions stay in that Chrome profile.

## Install

1. Extract the supplied ZIP on the computer running Chrome.
2. Open `chrome://extensions`, turn on **Developer mode**, and select **Load unpacked**.
3. Select the extracted `chrome-extension` folder. This development build is installed locally.

## Share a tab

1. Open the destination website and sign in yourself in Chrome.
2. In a new ChatGPT conversation with Agent Browser selected, ask it to call `pair_chrome`.
3. Return to the destination tab. Open **Agent Browser for Chrome** from the extensions menu, paste the one-time code, and select **แชร์แท็บนี้**.
4. In the same conversation, ask Agent Browser to check the shared tab with `chrome_status` and use the resulting session to operate the page.
5. Select **หยุดแชร์** in Chrome, or ask Agent Browser to close the session. Your Chrome tab stays open.

Desktop sessions require Chrome and the remote service to be online. Mobile ChatGPT can be a controller where it supports the Agent Browser app while desktop Chrome remains connected. Installing this extension directly into Chrome on a phone falls outside the desktop extension workflow.

## Tools and permissions

The existing private remote MCP app offers `pair_chrome`, `chrome_status`, and `chrome_read`. The same paired session works with `navigate`, `get_elements`, `type`, `click`, `scroll`, `screenshot`, and `close`. The app returns CSS viewport coordinates from `get_elements`. Recheck the page after navigation or a layout change.

The extension uses Chrome's Manifest V3 and debugger APIs to send only the supported commands to the approved tab. Chrome displays its debugger indicator while the tab is shared. Pairing codes are one-time and expire after five minutes. Sessions end after five minutes without a completed command. Moving the tab to a different website ends or blocks control. Agent commands to a different origin are rejected. The browser holds cookies and login state inside your profile. Selected page text, screenshots, and action results travel through the relay to ChatGPT. Stop sharing before opening pages with a login prompt, one-time code, payment fields or other data you do not want in chat. Detected login and payment screens block agent commands.

A lost connection or expired command is reported to the agent. Some commands may take effect before a connection drops. Check the tab before repeating an action that changes data. A restart of the Render Free relay clears pairing sessions. Browser data remains in the local profile and you can pair again.
