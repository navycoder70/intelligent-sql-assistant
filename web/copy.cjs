const fs = require("node:fs");
for (const name of ["index.html", "style.css"])
  fs.copyFileSync(name, "../api/wwwroot/" + name);
