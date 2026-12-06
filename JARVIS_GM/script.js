let recognition;

function startListening() {
  if (!("webkitSpeechRecognition" in window)) {
    alert("Speech recognition only works in Chrome / Edge");
    return;
  }

  recognition = new webkitSpeechRecognition();
  recognition.lang = "en-US";
  recognition.continuous = false;

  recognition.onresult = (e) => {
    const text = e.results[0][0].transcript;
    sendCommand(text);
  };

  recognition.start();
}

async function sendCommand(text) {
  await fetch("/command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ command: text }),
  });
}

async function loadLogs() {
  const res = await fetch("/logs");
  const text = await res.text();
  document.getElementById("logs").textContent = text;
}

setInterval(loadLogs, 2000);
loadLogs();
