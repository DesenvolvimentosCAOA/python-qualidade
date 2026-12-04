"use strict";

(function(){
  const SKIP_SELECTOR = "[data-daisy-skip], .no-daisy-auto";
  const DAISY_BADGE_TOKENS = new Set([
    "badge-neutral",
    "badge-primary",
    "badge-secondary",
    "badge-accent",
    "badge-ghost",
    "badge-info",
    "badge-success",
    "badge-warning",
    "badge-error",
    "badge-outline",
    "badge-xs",
    "badge-sm",
    "badge-md",
    "badge-lg",
  ]);

  function shouldSkip(el){
    return !el || !!el.closest(SKIP_SELECTOR);
  }

  function addClasses(el, classes){
    if (!el) return;
    classes.forEach((cls) => {
      if (cls) el.classList.add(cls);
    });
  }

  function hasToneClass(el, prefix){
    return Array.from(el.classList).some((cls) => cls.startsWith(prefix));
  }

  function enhanceButton(el){
    if (shouldSkip(el)) return;
    if (el.classList.contains("tab")) return;
    if (el.classList.contains("link")) return;
    if (el.classList.contains("choice-btn")) return;
    if (el.classList.contains("wizard-choice-btn")) return;
    if (el.classList.contains("js-theme-choose")) return;
    if (el.classList.contains("componentes-mode-card")) return;
    if (el.classList.contains("entradas-mode-card")) return;
    if (el.classList.contains("coleta-mode-card")) return;
    if (el.classList.contains("saida-mode-card")) return;

    const hasLegacyBtnVariant = Array.from(el.classList).some((cls) => cls.startsWith("btn-"));
    if (!el.classList.contains("btn") && !hasLegacyBtnVariant) return;

    if (!el.classList.contains("btn")) {
      addClasses(el, ["btn"]);
    }

    if (el.classList.contains("btn-danger")) {
      el.classList.remove("btn-danger");
      el.classList.add("btn-error");
    }
    if (el.classList.contains("btn-default")) {
      el.classList.remove("btn-default");
      el.classList.add("btn-ghost");
    }
  }

  function enhanceInput(el){
    if (shouldSkip(el)) return;
    const type = String(el.type || "text").toLowerCase();

    if (type === "hidden") return;

    if (type === "checkbox") {
      addClasses(el, ["checkbox"]);
      return;
    }

    if (type === "radio") {
      addClasses(el, ["radio"]);
      return;
    }

    if (type === "range") {
      addClasses(el, ["range"]);
      return;
    }

    if (type === "file") {
      addClasses(el, ["file-input", "file-input-bordered"]);
      return;
    }

    if (type === "button" || type === "submit" || type === "reset") {
      enhanceButton(el);
      return;
    }

    // DaisyUI also supports an input shell such as
    // <label class="input"><icon><input></label>. In that pattern the inner
    // native input must stay unstyled; adding another .input creates a second
    // border and breaks search bars across the application.
    const parent = el.parentElement;
    if (parent && parent.closest(".input, .sidebar-search, [data-daisy-input-shell]")) {
      el.classList.remove("input", "input-bordered");
      return;
    }

    if (!el.classList.contains("input")) {
      addClasses(el, ["input", "input-bordered"]);
    }
  }

  function enhanceSelect(el){
    if (shouldSkip(el)) return;
    addClasses(el, ["select", "select-bordered"]);
  }

  function enhanceTextArea(el){
    if (shouldSkip(el)) return;
    addClasses(el, ["textarea", "textarea-bordered"]);
  }

  function enhanceTable(el){
    if (shouldSkip(el)) return;
    addClasses(el, ["table"]);
  }

  function enhanceAlert(el){
    if (shouldSkip(el)) return;
    addClasses(el, ["alert"]);

    if (el.classList.contains("alert-danger")) addClasses(el, ["alert-error"]);
    if (el.classList.contains("alert-success")) addClasses(el, ["alert-success"]);
    if (el.classList.contains("alert-warning")) addClasses(el, ["alert-warning"]);
    if (el.classList.contains("alert-info")) addClasses(el, ["alert-info"]);

    if (!hasToneClass(el, "alert-")) {
      addClasses(el, ["alert-info"]);
    }
  }

  function enhanceBadge(el){
    if (shouldSkip(el)) return;
    if (!el.classList.contains("badge")) {
      addClasses(el, ["badge"]);
    }
  }

  function enhanceDialog(el){
    if (shouldSkip(el)) return;
    addClasses(el, ["modal"]);

    const hasBox = !!el.querySelector(":scope > .modal-box");
    if (hasBox) return;

    const first = el.firstElementChild;
    if (first) {
      addClasses(first, ["modal-box"]);
    }
  }

  function hasDaisyBadgeToken(el){
    if (!el || !el.classList) return false;
    return Array.from(el.classList).some((cls) => DAISY_BADGE_TOKENS.has(cls));
  }

  function enhanceButtonGroups(root){
    root.querySelectorAll(".btn-group").forEach((group) => {
      if (shouldSkip(group)) return;
      addClasses(group, ["join"]);
      Array.from(group.children).forEach((child) => {
        if (child.matches("button, a, input")) {
          addClasses(child, ["join-item"]);
          if (child.matches("button, input[type='button'], input[type='submit'], input[type='reset']")) {
            enhanceButton(child);
          }
        }
      });
    });
  }

  function enhanceBadgesByTone(root){
    root.querySelectorAll("[class*='badge-']").forEach((el) => {
      if (shouldSkip(el)) return;
      if (!hasDaisyBadgeToken(el)) return;
      if (!el.classList.contains("badge")) {
        addClasses(el, ["badge"]);
      }
    });
  }

  function cleanupBadgeFalsePositives(root){
    root.querySelectorAll(".inline-badge-stack.badge").forEach((el) => {
      el.classList.remove("badge");
    });
  }

  function enhanceRoot(root){
    if (!root || root.nodeType !== 1) return;

    if (root.matches("button, input[type='button'], input[type='submit'], input[type='reset']")) {
      enhanceButton(root);
    }
    if (root.matches("input")) enhanceInput(root);
    if (root.matches("select")) enhanceSelect(root);
    if (root.matches("textarea")) enhanceTextArea(root);
    if (root.matches("table")) enhanceTable(root);
    if (root.matches(".alert, .alert-danger, .alert-success, .alert-warning, .alert-info")) enhanceAlert(root);
    if (root.matches(".badge") || hasDaisyBadgeToken(root)) enhanceBadge(root);
    if (root.matches("dialog")) enhanceDialog(root);

    root.querySelectorAll("button, input[type='button'], input[type='submit'], input[type='reset']").forEach(enhanceButton);
    root.querySelectorAll("input").forEach(enhanceInput);
    root.querySelectorAll("select").forEach(enhanceSelect);
    root.querySelectorAll("textarea").forEach(enhanceTextArea);
    root.querySelectorAll("table").forEach(enhanceTable);
    root.querySelectorAll(".alert, .alert-danger, .alert-success, .alert-warning, .alert-info").forEach(enhanceAlert);
    root.querySelectorAll(".badge").forEach(enhanceBadge);
    root.querySelectorAll("dialog").forEach(enhanceDialog);

    enhanceBadgesByTone(root);
    cleanupBadgeFalsePositives(root);
    enhanceButtonGroups(root);
  }

  function startObserver(){
    if (typeof MutationObserver === "undefined") return;

    const observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => {
        mutation.addedNodes.forEach((node) => {
          if (node && node.nodeType === 1) {
            enhanceRoot(node);
          }
        });
      });
    });

    observer.observe(document.body, { childList: true, subtree: true });
  }

  function init(){
    if (!document.body) return;
    enhanceRoot(document.body);
    startObserver();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
