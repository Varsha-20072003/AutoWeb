"""Version 3 authoring format. Compile once into an inspectable, unapproved v2 job."""
from datetime import date
import json
import re

from .model import encode, filename, integer, require, validate

NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")


def compile_job(recipe, values=None):
    """Resolve whole-field references only. Components are flat, local step lists."""
    require(isinstance(recipe, dict) and type(recipe.get("version")) is int and recipe["version"] == 3,
            "Choose a version 3 recipe.")
    raw = encode(recipe)
    require(len(raw)<=1024**2,"Choose a recipe up to 1 MiB.")
    spec = json.loads(raw)
    fields = spec.pop("parameters", {})
    parts = spec.pop("components", {})
    outputs = spec.pop("outputs", {})
    values = {} if values is None else values
    require(all(isinstance(d, dict) and len(d) <= 64 and all(isinstance(k,str) and NAME.fullmatch(k) for k in d)
                for d in (fields, parts, outputs, values)) and values.keys() <= fields.keys(),
            "Use up to 64 named parameters, components and outputs. Check the supplied names.")
    bound = {}
    for name, field in fields.items():
        require(isinstance(field, dict) and field.keys() <= {"type","default","choices","label"},
                "Check the recipe input form.")
        value = values.get(name, field.get("default"))
        kind = field.get("type")
        if kind == "integer":
            require(integer(value, 0, 2**53-1), "Enter a whole number for "+name+".")
        else:
            require(kind in ("text","date","filename") and isinstance(value,str) and
                    0 < len(value) <= 2048 and value.strip(), "Enter a value for "+name+".")
            if kind == "date":
                require(re.fullmatch(r"\d{4}-\d\d-\d\d",value), "Use YYYY-MM-DD.")
                date.fromisoformat(value)
            if kind == "filename":
                filename(value)
        if "choices" in field:
            require(isinstance(field["choices"],list) and value in field["choices"],"Choose a listed value for "+name+".")
        bound[name] = value

    remaining=512*1024
    def resolve(item):
        nonlocal remaining
        if isinstance(item,list):
            return [resolve(x) for x in item]
        if isinstance(item,dict):
            if set(item)=={"$param"}:
                key=item["$param"]
                require(isinstance(key,str) and key in bound,"Unknown parameter reference.")
                remaining-=len(encode(bound[key]))
                require(remaining>=0,"Parameter expansion exceeds the job size limit.")
                return bound[key]
            return {k:resolve(v) for k,v in item.items()}
        return item

    def block(actions):
        return isinstance(actions,list) and 0<len(actions)<=200 and all(isinstance(a,dict) for a in actions)

    require(block(spec.get("steps")) and all(block(group) and all("op" in a for a in group)
                                             for group in parts.values()),"Choose non-nested step groups.")
    expanded=[]
    size=0
    sizes={k:len(encode(v)) for k,v in parts.items()}
    for step in spec["steps"]:
        if "use" in step:
            require(set(step)=={"use"} and isinstance(step["use"],str) and step["use"] in parts,
                    "Choose a defined component.")
            size+=sizes[step["use"]]
            expanded.extend(parts[step["use"]])
        else:
            expanded.append(step)
        require(size<=512*1024,"Expanded components exceed the job size limit.")
        require(len(expanded)<=200,"Use at most 200 expanded actions.")
    spec["steps"]=expanded
    require(len(encode(spec))<=512*1024,"Expanded steps exceed the job size limit.")
    spec=resolve(spec)
    require(len(encode(spec))<=512*1024,"Expanded recipe exceeds the job size limit.")
    spec["version"]=2
    spec.setdefault("policy",{"mode":"assisted"})
    targets=set()
    for key,index in outputs.items():
        require(integer(index,1,len(expanded)) and index not in targets,"Name distinct output steps by number.")
        step=spec["steps"][index-1]
        require(isinstance(step,dict) and step.get("op") in {"export","workbook","copy","stream","match","download","lookup"},
                "Choose a file-producing step for "+key+".")
        step["outputKey"]=key
        targets.add(index)
    return validate(spec)


def materialize(job, values=None):
    if isinstance(job,dict) and job.get("version")==3:
        return compile_job(job,values)
    require(not values,"Only version 3 recipes accept parameters.")
    return validate(job)
