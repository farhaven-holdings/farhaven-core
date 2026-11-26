"""Deterministic orthogonal space-allocation check, in feet, not building-code approval.

The agent traces affected original room(s), then partitions ALL their area into
labeled proposed spaces. Coordinates are measured or explicitly approximate.
This does not independently verify the agent's trace against the source image.
"""
import math

VERSION="2026-11-26.v1"
# Planning heuristics, not code minimums. Narrow intentional closets are different
# from unlabeled recesses in habitable/common spaces.
MIN_WIDTH={"living":3.5,"dining":3.5,"bedroom":3.5,"kitchen":3.5,
           "circulation":3.0,"storage":1.5,"bathroom":3.0,"wall":0.0,"utility":2.0}
EPS=1e-6

def rect(v):
    if not isinstance(v,list) or len(v)!=4 or any(type(n) not in (float,int) or not math.isfinite(n) for n in v):
        raise ValueError("Rectangle must be [x,y,width,depth] in feet")
    x,y,w,h=v
    if w<=0 or h<=0 or max(abs(x),abs(y),w,h)>500:
        raise ValueError("Invalid rectangle size")
    return x,y,x+w,y+h

def inside(r,x,y):
    return r[0]<x<r[2] and r[1]<y<r[3]

def validate_geometry(geometry, expected_kind=None):
    def fail(reason,**details):
        return {"status":"research_only","reason":reason,"version":VERSION,**details}
    if not isinstance(geometry,dict):
        return fail("complete_before_after_geometry_required")
    try:
        if geometry.get("units")!="ft" or not str(geometry.get("measurement_source") or "").strip():
            raise ValueError("Feet and measurement source required")
        host=geometry["before"]
        spaces=geometry["after"]
        if not isinstance(host,list) or not 1<=len(host)<=12 or not isinstance(spaces,list) or not 1<=len(spaces)<=20:
            raise ValueError("Bounded before/after room rectangles required")
        hosts=[rect(x) for x in host]
        allocated=[]
        labels={}
        for s in spaces:
            name=s["name"];kind=s["kind"]
            if not isinstance(name,str) or not name.strip() or name in labels or kind not in MIN_WIDTH:
                raise ValueError("Unique named spaces with supported purposes required")
            if kind!="wall" and (not isinstance(s.get("access"),str) or not s["access"].strip()):
                raise ValueError("Each space needs an intentional access description")
            if not isinstance(s["rectangles"],list) or not s["rectangles"]:
                raise ValueError("Space geometry required")
            labels[name]=kind
            allocated.extend((name,rect(v)) for v in s["rectangles"])
        if len(allocated)>32:
            raise ValueError("Too many rectangles; split into affected rooms")
        new_name=geometry["new_room"]
        if new_name not in labels or (expected_kind and labels[new_name]!=expected_kind):
            raise ValueError("New room missing or incorrect purpose")
        if sum(n==new_name for n,r in allocated)!=1:
            raise ValueError("New room must be a single rectangle in this validator")
        # All intersections are rectangular elementary grid cells. Check exact
        # coverage, not merely total area (equal-size overlap and gaps can cancel).
        xs=sorted({x for r in hosts+[r for n,r in allocated] for x in (r[0],r[2])})
        ys=sorted({y for r in hosts+[r for n,r in allocated] for y in (r[1],r[3])})
        grid={};areas={n:0.0 for n in labels};before_area=0.0
        for i in range(len(xs)-1):
            for j in range(len(ys)-1):
                x=(xs[i]+xs[i+1])/2;y=(ys[j]+ys[j+1])/2
                area=(xs[i+1]-xs[i])*(ys[j+1]-ys[j])
                if area<=EPS:
                    continue
                origin=sum(inside(r,x,y) for r in hosts)
                matches=[n for n,r in allocated if inside(r,x,y)]
                if origin>1:
                    return fail("overlapping_original_footprints")
                if not origin and matches:
                    return fail("new_space_outside_original_footprint",space=matches[0])
                if origin:
                    before_area+=area
                    if len(matches)!=1:
                        return fail("unallocated_residual_space" if not matches else "overlapping_allocations",
                                    location_ft=[round(x,3),round(y,3)],area_sqft=round(area,3))
                    grid[i,j]=matches[0];areas[matches[0]]+=area
        for name,kind in labels.items():
            cells={k for k,v in grid.items() if v==name}
            if not cells:
                return fail("empty_space",space=name)
            seen=set();pending=[next(iter(cells))]
            while pending:
                i,j=pending.pop()
                if (i,j) in seen:continue
                seen.add((i,j))
                pending.extend(k for k in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)) if k in cells and k not in seen)
            if seen!=cells:
                return fail("disconnected_space",space=name)
            for i,j in cells:
                left=right=i;top=bottom=j
                while (left-1,j) in cells:left-=1
                while (right+1,j) in cells:right+=1
                while (i,top-1) in cells:top-=1
                while (i,bottom+1) in cells:bottom+=1
                w=xs[right+1]-xs[left];h=ys[bottom+1]-ys[top]
                if min(w,h)+EPS<MIN_WIDTH[kind]:
                    return fail("narrow_unusable_space",space=name,purpose=kind,
                                width_ft=round(w,3),depth_ft=round(h,3),
                                heuristic_min_ft=MIN_WIDTH[kind])
        nr=next(r for n,r in allocated if n==new_name)
        return {"status":"geometry_passed","version":VERSION,"before_sqft":round(before_area,3),
                "after_sqft":{n:round(a,3) for n,a in areas.items()},"new_rect_ft":[nr[0],nr[1],nr[2]-nr[0],nr[3]-nr[1]],
                "host_bounds_ft":[min(r[0] for r in hosts),min(r[1] for r in hosts),max(r[2] for r in hosts)-min(r[0] for r in hosts),max(r[3] for r in hosts)-min(r[1] for r in hosts)],
                "note":"Agent-traced orthogonal geometry only; verify actual measurements, doors, fixture clearances, furniture, code and construction."}
    except (ValueError,KeyError,TypeError,AttributeError) as e:
        return fail("invalid_geometry",detail=str(e))

def zone_matches_geometry(zone,geometry,checked):
    """Bind drawn rectangle to measured geometry instead of independently guessing pixels."""
    try:
        frame=geometry["image_frame"]
        fx,fy,fw,fh=rect([frame[k] for k in ("x","y","width","height")])
        if not (0<=fx<fw<=1 and 0<=fy<fh<=1):
            return False
        hx,hy,hw,hh=checked["host_bounds_ft"]
        nx,ny,nw,nh=checked["new_rect_ft"]
        expected=[fx+(nx-hx)/hw*(fw-fx),fy+(ny-hy)/hh*(fh-fy),nw/hw*(fw-fx),nh/hh*(fh-fy)]
        actual=[zone[k] for k in ("x","y","width","height")]
        return all(type(a) in (int,float) and math.isfinite(a) and abs(a-b)<=.005 for a,b in zip(actual,expected))
    except (KeyError,ValueError,TypeError,ZeroDivisionError):
        return False
