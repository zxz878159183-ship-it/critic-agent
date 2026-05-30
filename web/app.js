const form = document.querySelector("#analysis-form");
const composer = document.querySelector("#composer");
const questionInput = document.querySelector("#question");
const loading = document.querySelector("#loading");
const loadingText = document.querySelector("#loading-text");
const result = document.querySelector("#result");
const errorBox = document.querySelector("#error");
const button = form.querySelector("button");

const loadingMessages = [
  "正在理解你的意思……",
  "正在寻找你可能忽略的点……",
  "正在思考方法……",
  "正在核验可执行性……",
];

let loadingTimer = null;
let loadingIndex = 0;

function setLoading(active) {
  loading.hidden = !active;
  button.disabled = active;
  if (active) {
    composer.classList.add("is-collapsed");
    loadingIndex = 0;
    loadingText.textContent = loadingMessages[loadingIndex];
    loadingTimer = window.setInterval(() => {
      loadingIndex = (loadingIndex + 1) % loadingMessages.length;
      loadingText.style.opacity = "0";
      window.setTimeout(() => {
        loadingText.textContent = loadingMessages[loadingIndex];
        loadingText.style.opacity = "1";
      }, 220);
    }, 2500);
    return;
  }

  composer.classList.remove("is-collapsed");
  window.clearInterval(loadingTimer);
  loadingTimer = null;
}

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) {
    showError("请输入一个想法或决策。");
    return;
  }

  result.innerHTML = "";
  errorBox.hidden = true;
  setLoading(true);

  try {
    const response = await fetch("/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });

    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "生成失败");
    }

    result.innerHTML = payload.html;
  } catch (error) {
    showError(error.message || "生成失败，请稍后重试。");
  } finally {
    setLoading(false);
  }
});
