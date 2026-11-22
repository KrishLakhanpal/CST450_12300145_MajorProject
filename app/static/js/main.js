document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("[data-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var target = button.dataset.toggle;
      document.getElementById(target).classList.toggle("open");
      if (target === "sidebar") {
        document.querySelector(".sidebar-backdrop").classList.toggle("open");
      }
    });
  });

  document.querySelectorAll(".sidebar-backdrop").forEach(function (backdrop) {
    backdrop.addEventListener("click", function () {
      document.getElementById("sidebar").classList.remove("open");
      backdrop.classList.remove("open");
    });
  });

  document.querySelectorAll(".flash-close").forEach(function (button) {
    button.addEventListener("click", function () {
      button.parentElement.remove();
    });
  });

  var typeSelect = document.querySelector("[data-show-options]");
  if (typeSelect) {
    var showOptions = function () {
      document.getElementById("options-group").style.display = typeSelect.value === "select" ? "" : "none";
    };
    typeSelect.addEventListener("change", showOptions);
    showOptions();
  }

  document.querySelectorAll("[data-select-all]").forEach(function (master) {
    var form = master.closest("form");
    var boxes = form.querySelectorAll("input[name='" + master.dataset.selectAll + "']");
    var counter = form.querySelector("[data-selected-count]");
    var update = function () {
      var checked = Array.prototype.filter.call(boxes, function (b) { return b.checked; }).length;
      if (counter) counter.textContent = checked + " selected";
      master.checked = checked === boxes.length;
      master.indeterminate = checked > 0 && checked < boxes.length;
    };
    master.addEventListener("change", function () {
      boxes.forEach(function (b) { b.checked = master.checked; });
      update();
    });
    boxes.forEach(function (b) { b.addEventListener("change", update); });
  });

  setUpLinkedSelects();

  document.querySelectorAll("[data-interview-mode]").forEach(function (select) {
    var form = select.form;
    var update = function () {
      form.querySelectorAll("[data-mode-field]").forEach(function (group) {
        var show = group.dataset.modeField.split(",").indexOf(select.value) >= 0;
        group.style.display = show ? "" : "none";
        var input = group.querySelector("input");
        input.required = show && (select.value === "In person" || select.value === "Online");
        if (!show) input.value = "";
      });
    };
    select.addEventListener("change", update);
    update();
  });
  setUpValidation();

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm)) {
        event.preventDefault();
      }
    });
  });
});

/* Form validation: checks fields in the browser before submitting and shows errors from the server
   next to the fields they belong to. The server checks everything again, this only saves a round trip. */

function fieldLabel(el) {
  var label = el.id && document.querySelector("label[for='" + el.id + "']");
  if (!label) label = el.closest(".form-group") && el.closest(".form-group").querySelector("label");
  var text = label ? label.childNodes[0].textContent : (el.getAttribute("aria-label") || el.name);
  return text.replace("*", "").trim() || "This field";
}

function fieldMessage(el) {
  var label = fieldLabel(el);
  var v = el.validity;
  var isText = el.tagName === "TEXTAREA" || ["text", "email", "tel", "url", "search", "password"].indexOf(el.type) >= 0;
  if (el.required && isText && !el.value.trim()) return label + " is required.";
  if (v.valueMissing) return el.tagName === "SELECT" ? "Choose a " + label.toLowerCase() + "." : label + " is required.";
  if (v.badInput) return label + " must be a number.";
  if (v.typeMismatch && el.type === "email") return "Enter a valid email address, for example name@example.com.";
  if (v.typeMismatch && el.type === "url") return "Enter a full link for " + label + ", starting with https://";
  var length = el.value.trim().length;
  if (v.tooShort || (el.minLength > 0 && length > 0 && length < el.minLength)) {
    return label + " must be at least " + el.minLength + " characters.";
  }
  if (v.tooLong) return label + " must be at most " + el.maxLength + " characters.";
  if (v.rangeUnderflow || v.rangeOverflow) return label + " must be between " + el.min + " and " + el.max + ".";
  if (v.stepMismatch) return el.step === "1" || !el.step ? label + " must be a whole number." : "Enter a valid value for " + label + ".";
  if (v.patternMismatch) return el.title || label + " is not in the right format.";
  if (el.dataset.match) {
    var other = el.form.querySelector("[name='" + el.dataset.match + "']");
    if (other && el.value && el.value !== other.value) return "Passwords do not match.";
  }
  return "";
}

function showFieldError(el, message) {
  var group = el.closest(".form-group") || el.closest("td") || el.parentElement;
  var box = group.querySelector(".field-error");
  if (!message) {
    el.classList.remove("is-invalid");
    el.removeAttribute("aria-invalid");
    if (box) box.remove();
    return;
  }
  el.classList.add("is-invalid");
  el.setAttribute("aria-invalid", "true");
  if (!box) {
    box = document.createElement("p");
    box.className = "field-error";
    box.setAttribute("role", "alert");
    group.appendChild(box);
  }
  box.textContent = message;
}

function checkableFields(form) {
  return Array.prototype.filter.call(form.elements, function (el) {
    return el.name && !el.disabled && ["hidden", "submit", "button", "checkbox", "radio", "file"].indexOf(el.type) < 0;
  });
}

function setUpValidation() {
  document.querySelectorAll("form").forEach(function (form) {
    form.noValidate = true;
    checkableFields(form).forEach(function (el) {
      if (el.required) {
        var label = el.id && document.querySelector("label[for='" + el.id + "']");
        if (label) label.classList.add("required");
      }
      el.addEventListener("blur", function () {
        if (el.value || el.classList.contains("is-invalid")) showFieldError(el, fieldMessage(el));
      });
      el.addEventListener("input", function () {
        if (el.classList.contains("is-invalid")) showFieldError(el, fieldMessage(el));
      });
    });
    // capture phase, so an invalid form never reaches the confirm dialog or the server
    form.addEventListener("submit", function (event) {
      var first = null;
      checkableFields(form).forEach(function (el) {
        var message = fieldMessage(el);
        showFieldError(el, message);
        if (message && !first) first = el;
      });
      if (first) {
        event.preventDefault();
        event.stopImmediatePropagation();
        first.focus();
      }
    }, true);
  });

  var data = document.getElementById("form-errors");
  var errors = data ? JSON.parse(data.textContent || "{}") : {};
  var firstServerError = null;
  Object.keys(errors).forEach(function (name) {
    var el = document.querySelector("form[data-main-form] [name='" + name + "']") ||
             document.querySelector("[name='" + name + "']");
    if (!el) return;
    showFieldError(el, errors[name]);
    if (!firstServerError) firstServerError = el;
  });
  if (firstServerError) firstServerError.focus();
}

/* Linked dropdowns: a branch can belong to departments. When the department changes, only its branches
   (and branches without links) stay visible. */
function setUpLinkedSelects() {
  document.querySelectorAll("select[data-parent-select]").forEach(function (child) {
    var parent = child.form && child.form.querySelector("select[name='" + child.dataset.parentSelect + "']");
    if (!parent) return;
    var filter = function () {
      var chosen = parent.value;
      Array.prototype.forEach.call(child.options, function (option) {
        if (!option.value) return;
        var parents = option.dataset.parents ? option.dataset.parents.split(",") : [];
        var fits = !chosen || parents.length === 0 || parents.indexOf(chosen) >= 0;
        option.hidden = !fits;
        option.disabled = !fits;
        if (!fits && option.selected) child.value = "";
      });
      child.dispatchEvent(new Event("change"));
    };
    parent.addEventListener("change", filter);
    filter();
  });
}

/* Email templates: preview pop-up on the list, live preview and placeholder buttons on the edit page. */
document.addEventListener("DOMContentLoaded", function () {
  var dialog = document.getElementById("preview-dialog");
  if (dialog) {
    document.querySelectorAll("[data-preview]").forEach(function (button) {
      button.addEventListener("click", function () {
        document.getElementById("preview-title").textContent = button.dataset.previewTitle;
        document.getElementById("preview-frame").src = button.dataset.preview;
        dialog.showModal();
      });
    });
    dialog.querySelector("[data-close-preview]").addEventListener("click", function () { dialog.close(); });
    dialog.addEventListener("click", function (event) { if (event.target === dialog) dialog.close(); });
  }

  var form = document.getElementById("template-form");
  if (!form) return;
  var frame = document.getElementById("live-preview");
  var lastField = form.querySelector("#body");
  var timer = null;
  var refresh = function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      fetch(form.dataset.previewUrl, { method: "POST", body: new FormData(form) })
        .then(function (response) { return response.ok ? response.text() : null; })
        .then(function (html) { if (html) frame.srcdoc = html; });
    }, 400);
  };
  ["subject", "body"].forEach(function (name) {
    var field = form.querySelector("[name='" + name + "']");
    field.addEventListener("input", refresh);
    field.addEventListener("focus", function () { lastField = field; });
  });
  form.querySelectorAll("[data-insert]").forEach(function (button) {
    button.addEventListener("click", function () {
      var field = lastField;
      var start = field.selectionStart || field.value.length;
      var end = field.selectionEnd || start;
      field.value = field.value.slice(0, start) + button.dataset.insert + field.value.slice(end);
      field.focus();
      field.selectionStart = field.selectionEnd = start + button.dataset.insert.length;
      refresh();
    });
  });
});
