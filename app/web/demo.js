"use strict";
const script = document.createElement("script");
script.src = "/widget.js";
script.dataset.key = new URLSearchParams(location.search).get("key") || "";
document.body.append(script);
