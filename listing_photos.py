"""Display-only listing photo ingestion. No network, paid calls or gallery-review claims.

Consume explicit image fields on an authorized property record or already-retrieved
listing HTML with an exact structured address match. Do not guess CDN URLs or use
site-wide Open Graph images. Source permissions remain the fetcher's responsibility.
"""
import json
import re
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urlparse, parse_qsl
from filter_deals import property_key

PHOTO_HEADER="Photos / Video"
PHOTO_FIELDS=("primaryPhotoUrl","primaryPhoto","photoUrl","imageUrl","imgSrc","photoUrls","photos","images","image")
BAD_PATH=re.compile(r"(?:placeholder|no[-_]?photo|no[-_]?image|default[-_]?image|street[-_]?view|logo|avatar|headshot|staticmap|map[-_]?tile|floor[-_]?plan)",re.I)
IMAGE_PATH=re.compile(r"\.(?:jpe?g|png|webp|avif)$",re.I)
SENSITIVE_QUERY={"token","access_token","auth","authorization","signature","sig","key","api_key","expires","x-amz-signature","x-amz-credential","x-goog-signature","x-goog-credential"}

def https_url(value):
    if not isinstance(value,str) or len(value)>2048 or re.search(r'[\s<>"\x00-\x1f]',value):
        return None
    try:
        u=urlparse(value)
        if u.scheme!="https" or not u.hostname or "." not in u.hostname or u.username or u.password or u.port not in (None,443):
            return None
        if u.hostname.endswith((".local",".internal")) or any(k.casefold() in SENSITIVE_QUERY for k,_ in parse_qsl(u.query)):
            return None
        return value
    except ValueError:
        return None

def photo_url(value):
    value=https_url(value)
    if not value:return None
    path=urlparse(value).path
    if not IMAGE_PATH.search(path) or BAD_PATH.search(path):
        return None
    return value

def _urls(value):
    if isinstance(value,str):
        v=photo_url(value)
        if v:yield v
    elif isinstance(value,list):
        for item in value[:100]:
            yield from _urls(item)
    elif isinstance(value,dict):
        # Only explicit URL fields in a photo object. Never traverse unrelated agents/maps.
        if str(value.get("type","")).lower() in {"floorplan","map","streetview","logo"}:return
        for field in ("url","imageUrl","photoUrl","contentUrl","src"):
            if isinstance(value.get(field),str):
                yield from _urls(value[field])

def make_evidence(p,image,source,observed_on,method):
    key=property_key(p)
    image=photo_url(image)
    source=https_url(source)
    if not key or not image or not source:return None
    date.fromisoformat(observed_on)
    return {"property_key":key,"image_url":image,"source_url":source,"observed_on":observed_on,
            "method":method,"use":"display_only_not_availability_or_condition_verification"}

def provider_photo(record,p,checked_on):
    """The input is the provider's single matched property object, not a search card UI."""
    source=p.get("listing_url") or p.get("source_url")
    for field in PHOTO_FIELDS:
        for url in _urls(record.get(field)):
            e=make_evidence(p,url,source,checked_on.isoformat(),"provider."+field)
            if e:return e
    return None

def valid_photo(p,as_of):
    e=p.get("photo_evidence")
    if not isinstance(e,dict) or p.get("conflict") or p.get("enrichment_conflicts"):return None
    if e.get("property_key")!=property_key(p) or not property_key(p):return None
    try:
        observed=date.fromisoformat(e["observed_on"])
    except (KeyError,ValueError,TypeError):return None
    if observed!=as_of:return None
    method=e.get("method","")
    if method!="listing_jsonld" and method not in {"provider."+f for f in PHOTO_FIELDS}:return None
    return make_evidence(p,e.get("image_url"),e.get("source_url"),e["observed_on"],method)

class _LD(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False);self.active=False;self.buf=[];self.nodes=[]
    def handle_starttag(self,tag,attrs):
        if tag=="script" and dict(attrs).get("type","").lower().split(";")[0].strip()=="application/ld+json":
            self.active=True;self.buf=[]
    def handle_data(self,data):
        if self.active:self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=="script" and self.active:
            self.active=False
            try:self.nodes.append(json.loads("".join(self.buf)))
            except (ValueError,RecursionError):pass

def _nodes(x,depth=0):
    if depth>12:return
    if isinstance(x,list):
        for item in x[:200]:yield from _nodes(item,depth+1)
    elif isinstance(x,dict):
        yield x
        for field in ("@graph","mainEntity","about","itemOffered"):
            if field in x:yield from _nodes(x[field],depth+1)

def from_listing_html(p,html,source_url,observed_on):
    """Parse authorized page content only, fail closed if its address cannot be matched."""
    if not isinstance(html,str) or len(html)>8_000_000 or not https_url(source_url):return None
    parser=_LD()
    try:parser.feed(html)
    except (ValueError,RecursionError):return None
    for root in parser.nodes:
        for node in _nodes(root):
            a=node.get("address")
            if not isinstance(a,dict):continue
            found=property_key({"address":a.get("streetAddress"),"city":a.get("addressLocality"),
                                "state":a.get("addressRegion"),"zip":a.get("postalCode")})
            if found!=property_key(p) or not found:continue
            kinds=node.get("@type",[])
            if isinstance(kinds,str):kinds=[kinds]
            if not isinstance(kinds,list) or not any(k in {"SingleFamilyResidence","Residence","House","Apartment","Accommodation","RealEstateListing","Place","Product"} for k in kinds):continue
            for url in _urls(node.get("image")):
                e=make_evidence(p,url,source_url,observed_on,"listing_jsonld")
                if e:return e
    return None

def photo_report(rows,as_of):
    result={"with_photo":0,"missing_photo":0,"records":[]}
    for row in rows:
        p=row["property"]
        if row["status"] in {"excluded","archived","pending"}:continue
        e=valid_photo(p,as_of)
        result["with_photo" if e else "missing_photo"]+=1
        result["records"].append({"key":property_key(p),"address":p.get("address"),"photo_evidence":e,
                                  "reason":None if e else "source_did_not_supply_matched_display_photo"})
    return result
