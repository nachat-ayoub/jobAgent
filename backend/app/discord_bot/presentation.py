"""Native Discord embeds and narrowly scoped, owner-only opportunity actions.

The durable outbox retains its plain summary, while the presentation is
constructed from current local records at dispatch (no schema migration).
"""
from datetime import UTC, datetime
import re
from urllib.parse import urlsplit

import discord
from sqlalchemy import select
from app.applications.models import Application
from app.discovery.logs import error_category

from app.database import Activity
from app.discovery.availability import availability
from app.discovery.models import Job, SourceLimit
from app.discord_bot.messages import LOCAL, analysis_hint, clean, public_application
from app.discord_bot.models import Delivery
from app.matching.rules import VERSION

BLUE = 0x3B82F6
AMBER = 0xF59E0B
GREEN = 0x22C55E
RED = 0xEF4444
SLATE = 0x64748B
ACTION = re.compile(r"jobagent:(job|match):([1-9][0-9]{0,17}):(details|shortlist|dismiss):(discovered|shortlisted|dismissed)")


class RichNotice(str):
    """Retain the bounded plain-text fallback, with explicitly made UI payload."""
    def __new__(cls, text, embeds, components=()):
        result = super().__new__(cls, text)
        result.embeds = list(embeds)
        result.components = list(components)
        return result

    def payload(self):
        result = {"embeds":self.embeds,"allowed_mentions":{"parse":[]}}
        if self.components:
            result["components"] = self.components
        return result


def plain(text, limit=100):
    return discord.utils.escape_mentions(discord.utils.escape_markdown(clean(str(text or ""), limit)))[:limit] or "Unspecified"


def field(name, value, inline=True):
    return {"name":name,"value":value,"inline":inline}


def link(label, url):
    if not isinstance(url,str) or len(url)>512:
        return None
    try:
        parts=urlsplit(url)
        if parts.scheme not in {"https","http"} or not parts.hostname or parts.username or parts.password:
            return None
    except ValueError:
        return None
    return {"type":2,"style":5,"label":label,"url":url}


def row(buttons):
    visible = [button for button in buttons if button]
    return [{"type":1,"components":visible[:5]}] if visible else []


def interactive(kind, job, action, label, style):
    if job.state not in {"discovered","shortlisted","dismissed"}:
        return None
    return {"type":2,"style":style,"label":label,
            "custom_id":f"jobagent:{kind}:{job.id}:{action}:{job.state}"}


def job_card(job, when, *, kind="job", actions=True):
    status = availability(job,when)
    incomplete = bool(job.eligibility_review or job.description_is_snippet or not job.has_description or not job.company)
    label = ("Incomplete internship lead" if incomplete else
             "Internship with matching evidence" if kind=="match" else
             "Verified open internship" if status=="open" else "Internship to verify")
    current = (not incomplete and job.analysis_version==VERSION and not job.analysis_stale_reason
               and job.match_score is not None)
    score = f"{job.match_score}/100" if current else ("Insufficient evidence" if incomplete else "Pending review")
    color = AMBER if incomplete or status!="open" else GREEN if kind=="match" else BLUE
    availability_text = {"open":"Verified open","unverified":"Unverified","potentially_stale":"May be stale","closed":"Closed"}[status]
    source = "Jooble Morocco" if job.source=="jooble" else "Tavily web search" if job.source=="tavily" else plain(job.source,80)
    embed={
        "title":plain(job.title,240),"color":color,
        "author":{"name":label},
        "fields":[field("Company",plain(job.company)),field("Location",plain(job.location)),
                  field("Source",source),field("Published",str(job.published) if job.published else "Unknown"),
                  field("Availability",availability_text),field("Estimated match",score),
                  field("Evidence",plain(analysis_hint(job),600),False),
                  field("Local review",f"`{LOCAL}/jobs/{job.id}`",False)],
        "footer":{"text":f"JobAgent · Opportunity #{job.id} · {job.state.capitalize()} · Review before applying"},
    }
    # The previous transport already validates approved public posting links.
    # Do not expose arbitrary job URLs, private query arguments or credentials.
    public=public_application(job)
    posting=public.partition(": ")[2] if public else None
    buttons=[]
    if actions:
        buttons.append(interactive(kind,job,"details","Details",1))
        if job.state=="discovered" and status!="closed":
            buttons.append(interactive(kind,job,"shortlist","Shortlist",3))
        if job.state in {"discovered","shortlisted"}:
            buttons.append(interactive(kind,job,"dismiss","Dismiss",2))
    buttons.extend([link("Open posting",posting),link("Review locally",f"{LOCAL}/jobs/{job.id}")])
    return embed,row(buttons)


def generic_card(key,text):
    prefix,_,identity=key.partition(":")
    lines=text.splitlines()
    headline=plain(lines[0] if lines else "JobAgent notification",220)
    color=RED if prefix in {"error","ai","gmail"} else AMBER if prefix in {"reminder","invitation","approval","prepared"} else GREEN if prefix=="test" else BLUE
    reviewed = re.findall(r"http://127\.0\.0\.1:(?:8000|5173)(?:/(?:jobs/[0-9]+|applications/[0-9]+|discovery|interviews|inbox|activity|agent|settings))?",text)
    paragraphs=[]
    for line in lines[1:]:
        line=re.sub(r"\b(?:https?://)[^\s]+","",line)
        line=line.strip().rstrip(":")
        if line and line not in {"Review","Review locally","Review on your JobAgent desktop","All results","Check the activity log"}:
            paragraphs.append(plain(line,300))
    if prefix=="error" and ":" in identity:
        source=identity.rsplit(":",1)[0]
        label={"jooble":"Jooble Morocco","tavily":"Tavily web search"}.get(source,plain(source,80))
        headline="Discovery source needs attention"
        paragraphs.insert(0,"Source: "+label)
        paragraphs.append("Other sources may have returned results. Review Discovery search history for the reason.")
    embed={"title":headline,"color":color,"description":"\n".join(paragraphs)[:1600] or "Review this notification in JobAgent.",
           "footer":{"text":"JobAgent · Private notification"}}
    if prefix=="test":
        embed["title"]="Discord connection successful"
        embed["description"]="Your private JobAgent direct messages are connected."
    destination = reviewed[-1] if reviewed else None
    if prefix=="error":
        destination=LOCAL+"/discovery#search-history"
    buttons = [link("Open JobAgent",destination)]
    if prefix=="digest":
        for index,line in enumerate((line for line in lines if line.startswith(("Application: ","Employer posting: ","Jooble listing: "))),1):
            buttons.append(link(f"Posting {index}",line.partition(": ")[2]))
            if index>=3:
                break
    return RichNotice(text,[embed],row(buttons))


def present_delivery(db,key,now,text):
    prefix,_,identity=key.partition(":")
    if prefix in {"job","match"} and identity.isdigit():
        job=db.get(Job,int(identity))
        if job:
            embed,buttons=job_card(job,datetime.fromtimestamp(now,UTC),kind=prefix)
            return RichNotice(text,[embed],buttons)
    notice = generic_card(key,text)
    if prefix=="error" and ":" in identity:
        source=identity.rsplit(":",1)[0]
        gate=db.get(SourceLimit,source)
        if gate and gate.last_error:
            category=error_category({"error":gate.last_error})
            labels={"rate_limit":"Provider request limit","access_denied":"Access denied",
                    "authentication":"Credential or authentication problem","timeout":"Request timeout",
                    "not_found":"Endpoint not found","worker_error":"Provider or worker error"}
            notice.embeds[0]["fields"]=[field("Reason",labels[category],False)]
            if gate.available and gate.available>now:
                notice.embeds[0]["fields"].append(field("Earliest retry",f"<t:{int(gate.available)}:R>",False))
    return notice


def opportunity_action(db,cfg,custom_id,now):
    """Called only after current Discord owner + private DM verification."""
    parsed=ACTION.fullmatch(custom_id or "")
    if not parsed:
        return "This action is no longer available.",None
    kind,job_id,action,expected=parsed.groups()
    job=db.get(Job,int(job_id))
    delivery=db.get(Delivery,(cfg.owner,f"{kind}:{job_id}"))
    if not job or not delivery or delivery.state!="sent":
        return "This opportunity notification is no longer available.",None
    when=datetime.fromtimestamp(now,UTC)
    if action=="details":
        return "Current opportunity details.",job_card(job,when,kind=kind,actions=False)[0]
    desired="shortlisted" if action=="shortlist" else "dismissed"
    if job.state==desired:
        return "This opportunity is already "+desired+".",job_card(job,when,kind=kind,actions=False)[0]
    if job.state!=expected or job.state not in {"discovered","shortlisted"}:
        return "The opportunity has changed. Review its current state in JobAgent.",job_card(job,when,kind=kind,actions=False)[0]
    if desired=="shortlisted" and availability(job,when)=="closed":
        return "This listing is closed. Verify its availability in JobAgent first.",None
    if desired=="dismissed" and db.scalar(select(Application.id).where(Application.job_id==job.id).limit(1)):
        return "An application is already tracked for this listing. Review it in JobAgent instead.",None
    job.state=desired
    db.add(Activity(message="Discovery decision updated",created_at=when))
    db.flush()
    return ("Opportunity shortlisted." if desired=="shortlisted" else "Opportunity dismissed. Restore it from JobAgent if needed."),job_card(job,when,kind=kind,actions=False)[0]


def command_card(name,text):
    # Read-only slash commands use a bounded summary with native styling.
    embed={"title":{"jobs":"Recent opportunities","applications":"Application pipeline","interviews":"Upcoming interviews",
                    "help":"JobAgent commands","status":"Workspace status"}.get(name,"JobAgent"),
           "description":"\n".join(plain(line,320) for line in text.splitlines() if "http://" not in line and "https://" not in line)[:3500] or "No records yet.",
           "color":BLUE,"footer":{"text":"JobAgent · Private reply"}}
    return discord.Embed.from_dict(embed)


def command_view(name,text):
    """Link buttons for read-only command summaries, using only generated URLs."""
    path={"jobs":"/discovery","status":"","applications":"/applications","interviews":"/interviews","help":""}.get(name,"")
    view=discord.ui.View(timeout=180)
    view.add_item(discord.ui.Button(label="Open JobAgent",style=discord.ButtonStyle.link,url=LOCAL+path))
    if name=="jobs":
        lines=[line for line in text.splitlines() if line.startswith(("Application: ","Employer posting: ","Jooble listing: "))]
        for index,line in enumerate(lines[:3],1):
            button=link(f"Open posting {index}",line.partition(": ")[2])
            if button:
                view.add_item(discord.ui.Button(label=button["label"],style=discord.ButtonStyle.link,url=button["url"]))
    return view
