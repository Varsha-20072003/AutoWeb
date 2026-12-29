# AutoWeb

A lightweight web automation toolkit built from scratch with browser APIs. This first prototype runs inside a page you control. No packages, build step, or backend required.

Run `python -m http.server 4173 --bind 127.0.0.1` from the repository root and open `http://127.0.0.1:4173/demo.html` in a browser to run a local example. It fills a field, clicks a button, waits for a delayed result, and reads its text. The page should display **PASS**.

To use the prototype, load `autoweb.js` in your page and call the asynchronous runner with CSS selectors:

```js
const [message] = await AutoWeb.run([
  { action: "fill", selector: "#name", value: "Ada" },
  { action: "click", selector: "#submit" },
  { action: "text", selector: "#result" }
]);
```

Steps run in order. Each waits up to three seconds for a matching element. The return value contains the text readings in order. Actions use DOM events and cannot simulate trusted user input or cross page navigations.
