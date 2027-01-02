const API = "";
    const num = n => n.toLocaleString("en-IN");
    const pct = x => Math.round(x * 100) + "%";
    const el = id => document.getElementById(id);   // find an element by its id

    let budget = 1000000;    // remembered between chat messages
    let excluded = [];
    let extras = null;
    let briefUsed = false;

    function addItem(listId, text) {
      const item = document.createElement("li");
      item.textContent = text;
      el(listId).appendChild(item);
      return item;
    }

    
    function riskTag(value) {
      const percent = Math.round(value * 100);
      const tag = document.createElement("span");
      const level = value < 0.2 ? "low" : value <= 0.5 ? "medium" : "high";
      tag.className = "risk " + level;
      tag.textContent = percent + "%";
      return tag;
    }

    
    function updateChanges() {
      if (!extras) return;
      const dropped = extras.disagreements
        .filter(d => d.decision === "drop").map(d => d.name);
      const extraExclusions = excluded.some(name => !dropped.includes(name));
      el("change-box").hidden = briefUsed || budget !== 1000000 || extraExclusions;
    }

    function showPlan(plan) {
      const rows = el("plan-rows");
      rows.innerHTML = "";
      for (const c of plan.chosen) {
        const row = rows.insertRow();
        const values = [c.name, c.posts, "₹" + num(c.amount),
                        num(c.expected), num(c.low) + " to " + num(c.high),
                        riskTag(c.audit_risk), pct(c.trend_share)];
        for (const value of values) {
          row.insertCell().append(value);
        }
      }

      el("rejected").innerHTML = "";
      for (const c of plan.strongest_rejected) {
        const item = addItem("rejected", c.why +
          ". Expected views " + num(c.expected) +
          " (" + num(c.low) + " to " + num(c.high) + "), audit risk " +
          pct(c.audit_risk) + ", trend share " + pct(c.trend_share));
        const name = document.createElement("b");
        name.className = "name";
        name.textContent = c.name;
        item.prepend(name);
      }

      // Total spent bar
      const used = plan.spent / plan.budget * 100;
      el("spent").textContent = "₹" + num(plan.spent);
      el("status").textContent = "of ₹" + num(plan.budget) + " budget";
      el("bar").style.width = used + "%";
      el("percent").textContent = used.toFixed(2) + "%";

      // A new plan always needs a new approval
      updateChanges();
      el("approve").disabled = false;
      el("approval").textContent =
        "Not approved. Nothing is spent without a person approving.";
    }

    
    async function post(path, body) {
      const response = await fetch(API + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      if (!response.ok) throw new Error("Server error");
      return response.json();
    }

    
    function setBusy(busy) {
      el("send").disabled = busy;
      el("brief-button").disabled = busy;
    }

    async function loadPlan() {
      setBusy(true);
      try {
        const response = await fetch(API + "/plan?budget=1000000");
        if (!response.ok) throw new Error("Server error");
        showPlan(await response.json());
      } catch (error) {
        el("status").textContent =
          "Could not load the plan. Check that the backend is running.";
      }
      setBusy(false);
    }

    async function loadExtras() {
      try {
        const response = await fetch(API + "/extras");
        if (!response.ok) throw new Error("Server error");
        extras = await response.json();
        for (const d of extras.disagreements) {
          addItem("disagreements", d.name + " (" + d.decision + "): " + d.reason);
        }
        for (const text of extras.what_would_change) addItem("changes", text);
        updateChanges();
      } catch (error) {
        addItem("disagreements", "Could not load this section. Please refresh.");
      }
    }

    async function sendMessage() {
      const message = el("message").value.trim();
      if (!message || el("send").disabled) return;

      setBusy(true);
      el("reply").textContent = "Thinking...";
      try {
        const data = await post("/chat", { message, budget, excluded });
        budget = data.budget;
        excluded = data.excluded;
        showPlan(data.plan);
        el("reply").textContent = data.reply;
        el("message").value = "";
      } catch (error) {
        el("reply").textContent = "Sorry, that did not work. Please try again.";
      }
      setBusy(false);
    }

    async function sendBrief() {
      const text = el("brief").value.trim();
      if (!text) return;

      setBusy(true);
      el("understood").textContent = "Reading your brief...";
      try {
        const data = await post("/brief", { text });
        const u = data.understood;
        const summary = "topics: " + u.topics.join(", ") +
          ". Avoiding: " + u.avoid.join(", ");

        if (data.error) {
          el("understood").textContent = data.error + " Understood: " + summary +
            ". The plan below is unchanged.";
        } else {
          budget = data.budget;
          excluded = data.excluded;
          briefUsed = true;
          el("change-box").hidden = true;
          showPlan(data.plan);
          el("reply").textContent = "";
          el("understood").textContent = "Understood: " + summary +
            ". Creators considered: " + data.creators_considered;
        }
      } catch (error) {
        el("understood").textContent =
          "Could not read the brief. The plan below is unchanged.";
      }
      setBusy(false);
    }

    el("send").onclick = sendMessage;
    el("brief-button").onclick = sendBrief;
    el("message").onkeydown = e => {
      if (e.key === "Enter") sendMessage();
    };
    el("approve").onclick = () => {
      el("approve").disabled = true;
      el("approval").textContent =
        "Plan approved on this page. No money has been sent.";
    };
    window.addEventListener("scroll", () => {
      el("title").classList.toggle("small", window.scrollY > 30);
    });

    loadPlan();
    loadExtras();