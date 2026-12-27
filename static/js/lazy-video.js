/*
 * لود تنبل ویدیوهای جلسات.
 *
 * هر ویدیو با preload="none" و آدرس در <source data-src="..."> رندر می‌شود؛
 * تا کلیک کاربر روی دکمه‌ی [data-lazy-play] هیچ درخواستی به فایل ویدیو ارسال
 * نمی‌شود. با اولین کلیک، src ست و ویدیو بارگذاری و پخش می‌شود.
 *
 * استفاده در قالب:
 *   <div class="relative" data-lazy-video>
 *     <video preload="none"><source data-src="..."></video>
 *     <button data-lazy-play>…</button>
 *   </div>
 */
(function () {
  "use strict";

  function bind(shell) {
    if (shell.getAttribute("data-lazy-ready") === "1") return;
    var video = shell.querySelector("video");
    var button = shell.querySelector("[data-lazy-play]");
    var source = video ? video.querySelector("source[data-src]") : null;
    if (!video || !source) return;
    shell.setAttribute("data-lazy-ready", "1");

    function start() {
      if (!source.getAttribute("src")) {
        source.setAttribute("src", source.getAttribute("data-src"));
        video.load();
      }
      // فقط یک ویدیو هم‌زمان پخش شود تا پهنای باند بین چند فایل تقسیم نشود.
      var others = document.querySelectorAll(
        "[data-lazy-video] video, video[data-course-video]"
      );
      for (var i = 0; i < others.length; i++) {
        if (others[i] !== video && !others[i].paused) others[i].pause();
      }
      if (button) {
        button.remove();
        button = null;
      }
      var attempt = video.play();
      if (attempt && attempt.catch) attempt.catch(function () {});
    }

    if (button) {
      button.addEventListener("click", function (event) {
        event.preventDefault();
        start();
      });
    }
  }

  function init() {
    var shells = document.querySelectorAll("[data-lazy-video]");
    for (var i = 0; i < shells.length; i++) bind(shells[i]);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
