const fs = require("fs");
const say = require("say");
const { google } = require("googleapis");
const express = require("express");

const SCOPES = ["https://www.googleapis.com/auth/gmail.modify"];
const TOKEN_PATH = "token.json";
const CREDENTIALS_PATH = "credentials.json";
const STATUS_FILE = "sunday_status.json";

let lastCommand = "";
let readingEmails = false;
const webLogs = [];
let reportedEmails = []; // ONLY emails from last report

// ---------------- SPEAK ----------------
function speak(text) {
  return new Promise((resolve) => {
    console.log("AI:", text);
    webLogs.push("AI: " + text);
    if (webLogs.length > 200) webLogs.shift();
    say.speak(text, undefined, 1.0, () => resolve());
  });
}

function wait(ms) {
  return new Promise((res) => setTimeout(res, ms));
}

// ---------------- AUTH ----------------
function authorize(callback) {
  const credentials = JSON.parse(fs.readFileSync(CREDENTIALS_PATH));
  const { client_secret, client_id, redirect_uris } =
    credentials.installed;

  const oAuth2Client = new google.auth.OAuth2(
    client_id,
    client_secret,
    redirect_uris[0]
  );

  if (fs.existsSync(TOKEN_PATH)) {
    oAuth2Client.setCredentials(
      JSON.parse(fs.readFileSync(TOKEN_PATH))
    );
    callback(oAuth2Client);
  }
}

// ---------------- EMAIL REPORT ----------------
async function getEmails(auth) {
  if (readingEmails) return;
  readingEmails = true;
  reportedEmails = [];

  const gmail = google.gmail({ version: "v1", auth });

  const res = await gmail.users.messages.list({
    userId: "me",
    maxResults: 5,
    labelIds: ["INBOX"],
  });

  const messages = res.data.messages || [];

  if (messages.length === 0) {
    await speak("You have no new emails.");
    readingEmails = false;
    return;
  }

  await speak(
    `You have ${messages.length} new emails. I will read them one by one.`
  );

  for (let i = 0; i < messages.length; i++) {
    const msg = await gmail.users.messages.get({
      userId: "me",
      id: messages[i].id,
    });

    reportedEmails.push(messages[i].id);

    const headers = msg.data.payload.headers;
    const from =
      headers.find((h) => h.name === "From")?.value || "Unknown sender";
    const subject =
      headers.find((h) => h.name === "Subject")?.value || "No subject";

    console.log(`\n${i + 1}) ${from}`);
    console.log(`- ${subject}`);

    await speak(`Email ${i + 1}. From ${from}.`);
    await wait(1200);
    await speak(`Subject: ${subject}.`);
    await wait(2500);
  }

  await speak(
    "You can say delete followed by the email number, or say delete all."
  );
  readingEmails = false;
}

// ---------------- DELETE LOGIC ----------------
async function deleteEmailByNumber(number) {
  if (reportedEmails.length === 0) {
    await speak("No reported emails to delete.");
    return;
  }

  const index = number - 1;
  if (!reportedEmails[index]) {
    await speak("Invalid email number.");
    return;
  }

  authorize(async (auth) => {
    const gmail = google.gmail({ version: "v1", auth });

    await gmail.users.messages.trash({
      userId: "me",
      id: reportedEmails[index],
    });

    await speak(`Email ${number} deleted.`);
  });
}

async function deleteAllEmails() {
  if (reportedEmails.length === 0) {
    await speak("No reported emails to delete.");
    return;
  }

  authorize(async (auth) => {
    const gmail = google.gmail({ version: "v1", auth });

    for (const id of reportedEmails) {
      await gmail.users.messages.trash({
        userId: "me",
        id,
      });
    }

    reportedEmails = [];
    await speak("All reported emails have been deleted.");
  });
}

// ---------------- COMMAND HANDLER ----------------
function handleCommand(command) {
  const cmd = command.toLowerCase();

  if (cmd === "hello") {
    speak("Hello sir. Say report to hear your emails.");
    return;
  }

  if (cmd === "report") {
    authorize(getEmails);
    return;
  }

  if (cmd.startsWith("delete all")) {
    deleteAllEmails();
    return;
  }

  if (cmd.startsWith("delete")) {
    const num = parseInt(cmd.replace("delete", "").trim());
    if (!isNaN(num)) {
      deleteEmailByNumber(num);
      return;
    }
  }
}

// ---------------- WATCH FILE ----------------
setInterval(() => {
  if (!fs.existsSync(STATUS_FILE)) return;

  try {
    const raw = fs.readFileSync(STATUS_FILE, "utf8").trim();
    if (!raw) return; // empty file protection

    const data = JSON.parse(raw);

    if (data.user_command && data.user_command !== lastCommand) {
      lastCommand = data.user_command;
      handleCommand(data.user_command);
    }
  } catch (err) {
    // Ignore partial writes, DO NOT crash
  }
}, 500);


// ---------------- START ----------------
speak("Jarvis G M online. Say hello.");
// ---------------- WEB UI SERVER (minimal, no Gmail actions) ----------------
const app = express();
app.use(express.json());
// Serve only the UI files explicitly (never the folder: it holds credentials.json/token.json).
const path = require("path");
for (const f of ["index.html", "script.js", "style.css"]) {
  app.get(f === "index.html" ? ["/", "/index.html"] : "/" + f, (req, res) =>
    res.sendFile(path.join(__dirname, f))
  );
}
app.post("/command", (req, res) => {
  const command = String((req.body && req.body.command) || "").trim().toLowerCase();
  webLogs.push("You: " + command);
  if (command === "hello") {
    handleCommand(command); // speaks a greeting only
    return res.json({ ok: true });
  }
  // Gmail actions (report/delete) are intentionally not exposed to the web UI.
  webLogs.push("Web UI only supports 'hello'. Use the voice app for Gmail commands.");
  res.json({ ok: false, message: "Command not supported from web UI" });
});
app.get("/logs", (req, res) => {
  res.type("text/plain").send(webLogs.join("\n"));
});
app.listen(3000, "127.0.0.1", () => console.log("Web UI at http://127.0.0.1:3000"));

