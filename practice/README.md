# AutoWeb practice kit

For the [19-minute AutoWeb 6 lesson](https://github.com/Varsha-20072003/AutoWeb/tree/tutorials). All names, shipments and amounts in the practice files are fictional. Use the files only on a computer where automation and a local test website are permitted.

Extract the **practice** folder beside the outer `setup.py`. If your ZIP tool creates a second practice folder, move the inner folder up one level. From CMD in the outer folder, `dir practice` should list `sales.csv`, `shipment.py`, and `site`. Install or update AutoWeb using the [Windows guide](https://github.com/Varsha-20072003/AutoWeb/blob/main/docs/start-here.md).

## Excel

In Studio choose **Create**, enter `Make a CSV chart with grouped totals every weekday at 09:30`, and choose **Suggest steps → Excel & CSV**. Use the full path of `practice\sales.csv` and the fields `region` and `amount`. Choose grouped totals and `sales.xlsx`. Preview, save for testing and run one supervised test. Expect a total of 48 with North 36 and South 12. Leave the schedule off after the exercise unless you want it to recur. Studio resolves relative file paths under its own workspace.

## Browser recording

In a first CMD window, from the outer folder, serve just the practice site. Leave the command running while using this page.

```cmd
python -m http.server 8765 --bind 127.0.0.1 --directory practice/site
```

1. Visit `http://127.0.0.1:8765/` and try reference `007`. Expect **Ready for pickup**. The other sample reference is `008`, which returns **In transit**.
2. In **Create → Record**, use the same local URL and an approved browser. Choose **Open website** and then **Start recording**. Type `007` in the new window and click **Find shipment**. Return to Studio and click **Finish**.
3. Expand the fill action to find the exact variable. The lesson shows `field_1`. Under **Variables and advanced settings → Input values (JSON)**, set `{"field_1":"007"}`, substituting your actual field name.
4. Add a **wait** after the click with CSS selector `#status`. Give the job a unique name and ID. Save for testing, choose a supervised test, review any permissions and choose **Start now** in Activity when prompted. Check History. Wait checks that the result appeared. The Python example checks its value.

## Python

Open a second CMD window in the outer folder. Run one command for your chosen browser.

```cmd
python practice\shipment.py edge
```

```cmd
python practice\shipment.py chrome
```

A successful run prints `007 Ready for pickup` and writes a timestamped JSON file in the outer folder. Check that the saved reference is the string `"007"`. To try the error path, copy the script within the practice folder, replace `reference = "007"` with `reference = "999"` in that copy and run it. The copy should stop with an unexpected status and leave earlier results alone.

Stop the practice server with **Ctrl+C** in the first window. If the port is already in use, identify the other local service before continuing. Do not serve the outer folder or any folder containing private data.
