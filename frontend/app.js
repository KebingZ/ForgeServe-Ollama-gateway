const form = document.querySelector("#chat-form");
const promptInput = document.querySelector("#prompt");
const apiKeyInput = document.querySelector("#api-key");
const modelInput = document.querySelector("#model");
const messages = document.querySelector("#messages");
const statusBadge = document.querySelector("#status");
const sendButton = document.querySelector("#send");
const stopButton = document.querySelector("#stop");
const newChatButton = document.querySelector("#new-chat");

let controller = null;
let activeRequestId = null;
let conversationId = null;
let chatHistory = [];

function addMessage(role, text = "") {
  const element = document.createElement("article");
  element.className = `message ${role}`;
  const label = document.createElement("small");
  label.textContent = role === "user" ? "You" : "ForgeServe";
  const content = document.createElement("span");
  content.textContent = text;
  element.append(label, content);
  messages.append(element);
  messages.scrollTop = messages.scrollHeight;
  return content;
}

function setRunning(running) {
  sendButton.disabled = running;
  stopButton.disabled = !running;
  newChatButton.disabled = running;
  statusBadge.textContent = running ? "streaming" : "idle";
}

async function createConversation(apiKey, title) {
  const response = await fetch("/api/v1/conversations", {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${apiKey}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ title: title.slice(0, 120) })
  });
  if (!response.ok) {
    const problem = await response.json();
    throw new Error(`${problem.code || response.status}: ${problem.detail || response.statusText}`);
  }
  return response.json();
}

function parseSSE(buffer) {
  const events = [];
  let boundary;
  while ((boundary = buffer.indexOf("\n\n")) !== -1) {
    const frame = buffer.slice(0, boundary);
    buffer = buffer.slice(boundary + 2);
    let event = "message";
    let data = "";
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (data) events.push({ event, data: JSON.parse(data) });
  }
  return { events, buffer };
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const prompt = promptInput.value.trim();
  const apiKey = apiKeyInput.value.trim();
  if (!prompt || !apiKey) return;

  addMessage("user", prompt);
  const output = addMessage("assistant");
  promptInput.value = "";
  controller = new AbortController();
  activeRequestId = null;
  setRunning(true);
  let completed = false;

  try {
    if (!conversationId) {
      const conversation = await createConversation(apiKey, prompt);
      conversationId = conversation.id;
    }
    chatHistory.push({ role: "user", content: prompt });

    const response = await fetch("/api/v1/chat/completions", {
      method: "POST",
      headers: {
        "Authorization": `Bearer ${apiKey}`,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        model: modelInput.value.trim() || null,
        conversation_id: conversationId,
        stream: true,
        max_tokens: 512,
        messages: chatHistory
      }),
      signal: controller.signal
    });
    if (!response.ok) {
      const problem = await response.json();
      throw new Error(`${problem.code || response.status}: ${problem.detail || response.statusText}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replaceAll("\r\n", "\n");
      const parsed = parseSSE(buffer);
      buffer = parsed.buffer;
      for (const item of parsed.events) {
        activeRequestId = item.data.request_id || activeRequestId;
        if (item.event === "token") output.textContent += item.data.token;
        if (item.event === "error") throw new Error(`${item.data.code}: ${item.data.detail}`);
        if (item.event === "completed") completed = true;
      }
      messages.scrollTop = messages.scrollHeight;
    }
    if (completed && output.textContent.trim()) {
      chatHistory.push({ role: "assistant", content: output.textContent });
    }
  } catch (error) {
    if (chatHistory.at(-1)?.role === "user") chatHistory.pop();
    if (error.name !== "AbortError") output.textContent += `\n\n[${error.message}]`;
  } finally {
    controller = null;
    activeRequestId = null;
    setRunning(false);
  }
});

newChatButton.addEventListener("click", () => {
  conversationId = null;
  chatHistory = [];
  messages.replaceChildren();
  addMessage("assistant", "New conversation started. Send a message when you are ready.");
  promptInput.focus();
});

stopButton.addEventListener("click", async () => {
  controller?.abort();
  if (activeRequestId) {
    await fetch(`/api/v1/chat/completions/${activeRequestId}`, {
      method: "DELETE",
      headers: { "Authorization": `Bearer ${apiKeyInput.value.trim()}` }
    }).catch(() => undefined);
  }
});
