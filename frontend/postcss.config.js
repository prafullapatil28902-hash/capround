// Pin Tailwind to this config file by absolute path to avoid the "cwd" gotcha
// where PostCSS resolves tailwind.config from the wrong directory.
const path = require("path");

module.exports = {
  plugins: {
    tailwindcss: { config: path.join(__dirname, "tailwind.config.js") },
    autoprefixer: {},
  },
};
