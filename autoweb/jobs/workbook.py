"""Create a local XLSX report. Only the internal SUM formula is executable."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

from ..tools.sheets import MAIN, REL, PKG, _column, write_workbook
from .model import require
from .reports import threshold


def report(path,rows,label,value,*,pivot=False,below=None):
    require(rows and len(rows)<=100000,"Supply 1–100,000 rows for a chart. Stream larger tables.")
    require(all(label in r and value in r and r.keys()==rows[0].keys() for r in rows),
            "Choose existing label and amount columns in a consistent table.")
    try:
        amounts=[Decimal(str(r[value])) for r in rows]
        require(all(a.is_finite() and abs(a.adjusted())<100 and len(a.as_tuple().digits)<=15 for a in amounts),
                "Choose numbers within Excel precision. Keep identifiers as text.")
    except InvalidOperation:
        raise ValueError("Choose a numeric series.") from None
    index=list(rows[0]).index(value)
    col=_column(index+1)
    labels=_column(list(rows[0]).index(label)+1)
    last=len(rows)+1
    end=min(last,51)
    with TemporaryDirectory(dir=path.parent) as tmp:
        book=Path(tmp)/"base.xlsx"
        sheets={"Summary":[{"Rows":len(rows),"Total":"0","Chart":"First 50 rows"}],"Data":rows}
        if pivot:
            from .actions import transform
            sheets["By group"]=transform(rows,dict(op="group",key=label,column=value))
        write_workbook(book,sheets)
        with ZipFile(book) as src, ZipFile(path,"x",ZIP_DEFLATED) as dest:
            for name in src.namelist():
                data=src.read(name)
                if name=="[Content_Types].xml":
                    root=ET.fromstring(data)
                    for part,kind in (("styles","spreadsheetml.styles"),("drawings/drawing1","drawing"),("charts/chart1","drawingml.chart")):
                        ET.SubElement(root,root.tag.split("}")[0]+"}Override",PartName=f"/xl/{part}.xml",
                                      ContentType="application/vnd.openxmlformats-officedocument."+kind+"+xml")
                    data=ET.tostring(root)
                elif name=="xl/_rels/workbook.xml.rels":
                    root=ET.fromstring(data)
                    ET.SubElement(root,"{"+PKG+"}Relationship",Id="styles",Type=REL+"/styles",Target="styles.xml")
                    data=ET.tostring(root)
                elif name.startswith("xl/worksheets/"):
                    sheet=ET.fromstring(data)
                    ns="{"+MAIN+"}"
                    for cell in sheet.find(ns+"sheetData")[0]:
                        cell.set("s","1")
                    if name.endswith("sheet1.xml"):
                        total=sheet.find(ns+"sheetData")[1][1]
                        total.remove(total[0])
                        total.set("t","n")
                        ET.SubElement(total,ns+"f").text=f"SUM(Data!{col}2:{col}{last})"
                        ET.SubElement(total,ns+"v").text=str(sum(amounts))
                        ET.SubElement(sheet,ns+"drawing",{"{"+REL+"}id":"drawing"})
                    elif name.endswith("sheet2.xml"):
                        for i,row in enumerate(sheet.find(ns+"sheetData")):
                            if i:
                                cell=row[index]
                                cell.remove(cell[0])
                                cell.set("t","n")
                                ET.SubElement(cell,ns+"v").text=str(amounts[i-1])
                        if below is not None:
                            rule=ET.SubElement(sheet,ns+"conditionalFormatting",sqref=f"{col}2:{col}{last}")
                            item=ET.SubElement(rule,ns+"cfRule",type="cellIs",operator="lessThan",priority="1",dxfId="0")
                            ET.SubElement(item,ns+"formula").text=threshold(below)
                    data=ET.tostring(sheet,encoding="utf-8")
                dest.writestr(name,data)
            dest.writestr("xl/styles.xml",f'''<styleSheet xmlns="{MAIN}">
              <fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FF106652"/></font></fonts>
              <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
              <borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>
              <cellXfs count="2"><xf xfId="0"/><xf xfId="0" fontId="1" applyFont="1"/></cellXfs>
              <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
              <dxfs count="1"><dxf><font><b/><color rgb="FFB42318"/></font></dxf></dxfs></styleSheet>''')
            for rel,target,kind in (("worksheets/_rels/sheet1.xml.rels","../drawings/drawing1.xml","drawing"),
                                    ("drawings/_rels/drawing1.xml.rels","../charts/chart1.xml","chart")):
                dest.writestr("xl/"+rel,f'<Relationships xmlns="{PKG}"><Relationship Id="{kind}" Type="{REL}/{kind}" Target="{target}"/></Relationships>')
            draw="http://schemas.openxmlformats.org/drawingml/2006/"
            dest.writestr("xl/drawings/drawing1.xml",f'''<wsDr xmlns="{draw}spreadsheetDrawing" xmlns:a="{draw}main">
              <oneCellAnchor><from><col>0</col><colOff>0</colOff><row>4</row><rowOff>0</rowOff></from>
              <ext cx="6200000" cy="3500000"/><graphicFrame macro=""><nvGraphicFramePr>
              <cNvPr id="2" name="Report"/><cNvGraphicFramePr/></nvGraphicFramePr>
              <xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xfrm><a:graphic>
              <a:graphicData uri="{draw}chart"><chart xmlns="{draw}chart" xmlns:r="{REL}" r:id="chart"/></a:graphicData>
              </a:graphic></graphicFrame><clientData/></oneCellAnchor></wsDr>''')
            dest.writestr("xl/charts/chart1.xml",f'''<chartSpace xmlns="{draw}chart"><chart><plotArea>
              <layout/><barChart><barDir val="col"/><grouping val="clustered"/><ser><idx val="0"/><order val="0"/>
              <cat><strRef><f>Data!{labels}2:{labels}{end}</f></strRef></cat>
              <val><numRef><f>Data!{col}2:{col}{end}</f></numRef></val></ser>
              <axId val="10"/><axId val="20"/></barChart>
              <catAx><axId val="10"/><scaling><orientation val="minMax"/></scaling><axPos val="b"/><crossAx val="20"/></catAx>
              <valAx><axId val="20"/><scaling><orientation val="minMax"/></scaling><axPos val="l"/><crossAx val="10"/></valAx>
              </plotArea><plotVisOnly val="1"/></chart></chartSpace>''')
