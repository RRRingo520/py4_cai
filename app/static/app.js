const habitsBody = document.querySelector("#habits-body");
const emptyHint = document.querySelector("#empty");
const statusLine = document.querySelector("#status");

let habits = [];

function setStatus(text, isError = false) {
  statusLine.textContent = text;
  statusLine.classList.toggle("error", isError);
}

function createCell(child) {
  const cell = document.createElement("td");
  cell.append(child);
  return cell;
}

function renderRow(habit, index) {
  const row = document.createElement("tr");
  row.dataset.index = String(index);

  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.maxLength = 100;
  nameInput.value = habit.name;
  nameInput.className = "input-name";

  const goalInput = document.createElement("input");
  goalInput.type = "number";
  goalInput.min = "1";
  goalInput.max = "365";
  goalInput.value = String(habit.goal);
  goalInput.className = "input-goal";

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "button danger";
  remove.textContent = "Remove";

  row.append(createCell(nameInput), createCell(goalInput), createCell(remove));
  return row;
}

function render() {
  habitsBody.replaceChildren(...habits.map(renderRow));
  emptyHint.hidden = habits.length > 0;
}

function readRows() {
  return Array.from(habitsBody.rows).map((row) => ({
    name: row.querySelector(".input-name").value.trim(),
    goal: Number(row.querySelector(".input-goal").value),
  }));
}

async function loadHabits() {
  try {
    const response = await fetch("/api/habits");
    if (!response.ok) {
      throw new Error(`GET /api/habits failed with ${response.status}`);
    }
    habits = await response.json();
    render();
    setStatus(`Loaded ${habits.length} habit(s) from the service.`);
  } catch (error) {
    setStatus(error.message, true);
  }
}

async function saveHabits() {
  const payload = readRows();
  if (payload.some((habit) => !habit.name)) {
    setStatus("Every habit needs a name.", true);
    return;
  }
  if (payload.some((habit) => !Number.isInteger(habit.goal) || habit.goal < 1)) {
    setStatus("Every goal must be a whole number of days.", true);
    return;
  }

  try {
    const response = await fetch("/api/habits", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      throw new Error(`POST /api/habits failed with ${response.status}`);
    }
    habits = await response.json();
    render();
    setStatus(`Saved ${habits.length} habit(s) at ${new Date().toLocaleTimeString()}.`);
  } catch (error) {
    setStatus(error.message, true);
  }
}

habitsBody.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) {
    return;
  }
  const row = button.closest("tr");
  habits.splice(Number(row.dataset.index), 1);
  render();
  setStatus("Habit removed from the list. Press Save all to keep the change.");
});

document.querySelector("#add").addEventListener("click", () => {
  habits.push({ name: "", goal: 30 });
  render();
  const rows = habitsBody.rows;
  const lastRow = rows[rows.length - 1];
  lastRow.querySelector(".input-name").focus();
  setStatus("New habit added. Fill in the name and press Save all.");
});

document.querySelector("#save").addEventListener("click", saveHabits);

loadHabits();
