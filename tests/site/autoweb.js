window.AutoWeb = (() => {
  async function find(selector) {
    const deadline = performance.now() + 3000;
    do {
      const element = document.querySelector(selector);
      if (element) return element;
      await new Promise(resolve => setTimeout(resolve, 50));
    } while (performance.now() < deadline);
    throw new Error(`Timed out waiting for ${selector}`);
  }

  async function run(steps) {
    const readings = [];
    for (const { action, selector, value } of steps) {
      const element = await find(selector);
      switch (action) {
        case "fill":
          if (!("value" in element)) throw new Error(`Cannot fill ${selector}`);
          element.value = value;
          element.dispatchEvent(new Event("input", { bubbles: true }));
          element.dispatchEvent(new Event("change", { bubbles: true }));
          break;
        case "click":
          element.click();
          break;
        case "text":
          readings.push(element.textContent.trim());
          break;
        default:
          throw new Error(`Unknown action: ${action}`);
      }
    }
    return readings;
  }

  return { run };
})();
