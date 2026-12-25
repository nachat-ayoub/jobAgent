"""Native Discord embeds and narrowly scoped, owner-only opportunity actions.

The durable outbox retains its plain summary, while the presentation is
constructed from current local records at dispatch (no schema migration).
"""
from datetime import UTC, datetime, time
import re
from urllib.parse import urlsplit

import discord
from sqlalchemy import select
from app.applications.models import Application
from app.discovery.logs import error_category

from app.database import Activity
from app.discovery.availability import availability
from app.discovery.models import Job, SourceLimit
from app.discovery.rules import CITIES, COUNTRIES, SOURCES, fold, safe_url
from app.discord_bot.messages import LOCAL, analysis_hint, clean, public_application
from app.discord_bot.models import Delivery
from app.matching.rules import VERSION

BLUE = 0x5865F2
AMBER = 0xF0B232
GREEN = 0x57F287
RED = 0xED4245
SLATE = 0x95A5A6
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


# Only fixed, known employer domains are eligible for a thumbnail. No arbitrary
# media URLs, job URL, private profile data, or company-name lookup goes to Google.
EMPLOYER_ICONS = {
    "inetum": "inetum.com", "alten": "alten.com", "nuitee": "nuitee.com",
    "scaleway": "scaleway.com", "devoteam": "devoteam.com", "sqli": "sqli.com",
    "coface": "coface.com", "scalian": "scalian.com", "trigo": "trigo-group.com",
    "talan": "talan.com", "digitalvirgo": "digitalvirgo.com", "wavestone": "wavestone.com",
    "theodo": "theodo.com", "forvismazars": "forvismazars.com",
}


def source_label(source):
    return {"jooble": "Jooble Morocco", "tavily": "Tavily web search",
            "linkedin-manual": "LinkedIn", "indeed-manual": "Indeed",
            "manual": "Manual import"}.get(source, SOURCES.get(source, source).split(" · ")[0])


def compact_location(location):
    parts = [part.strip() for part in (location or "").split(",") if part.strip()]
    # Only collapse a known city/region/country combination, never assume a
    # remote restriction or infer a country that wasn't reported.
    if len(parts) > 2:
        for country, aliases in COUNTRIES.items():
            if fold(parts[0]) in CITIES[country] and fold(parts[-1]) in aliases:
                return f"{parts[0]}, {country}"
    return location


def posting_link(job):
    approved = public_application(job)
    if approved:
        url = approved.partition(": ")[2]
        return url if len(url) <= 512 else None
    # Canonical LinkedIn posting IDs are public; strip tracking and fragments.
    # Do not link arbitrary imported domains or URLs supplied by untrusted text.
    if safe_url(job.url):
        parts = urlsplit(job.url)
        match = re.fullmatch(r"/jobs/view/(?:[A-Za-z0-9-]+-)?([0-9]{1,20})/?", parts.path)
        if (parts.scheme == "https" and parts.hostname in {"linkedin.com", "www.linkedin.com"}
                and parts.port is None and match):
            return "https://www.linkedin.com/jobs/view/" + match[1]
    return None


def publication_date(value):
    if not value:
        return "Unknown"
    stamp = int(datetime.combine(value, time(12), UTC).timestamp())
    return f"<t:{stamp}:D> · <t:{stamp}:R>"


def job_card(job, when, *, kind="job", actions=True, details=False):
    status = availability(job,when)
    incomplete = bool(job.eligibility_review or job.description_is_snippet or not job.has_description or not job.company)
    current = (not incomplete and job.analysis_version==VERSION and not job.analysis_stale_reason
               and job.match_score is not None)
    assessment_current = job.analysis_version == VERSION and not job.analysis_stale_reason
    estimate = job.fit_estimate if assessment_current else None
    if estimate is not None:
        score = f"{estimate}/100"
        if job.fit_status == "provisional":
            score += " · Provisional"
        if job.fit_confidence is not None:
            score += f"\n{job.fit_confidence}% evidence coverage"
    else:
        score = f"{job.match_score}/100" if current else "Pending review"
    neutral = job.state == "dismissed" or status == "closed"
    color = SLATE if neutral else AMBER if incomplete or status != "open" else GREEN
    availability_text = {"open":"Verified open","unverified":"Unverified",
                         "potentially_stale":"May be stale","closed":"Closed"}[status]
    state = {"discovered": "New opportunity", "shortlisted": "Saved", "dismissed": "Dismissed"}.get(job.state, "Opportunity")
    label = ("📁 SAVED OPPORTUNITY" if job.state == "shortlisted" else
             "DISMISSED OPPORTUNITY" if job.state == "dismissed" else
             "💼 NEW INTERNSHIP" if job.contract_kind not in {"junior_fulltime", "fulltime"} else "💼 NEW JOB")
    fields = [field("Compatibility", score), field("Published", publication_date(job.published))]
    if neutral:
        fields.append(field("Status", "Dismissed locally. Restore it in JobAgent." if job.state == "dismissed"
                            else "Closed or expired. Confirm availability before applying.", False))
    elif incomplete or status != "open":
        reason = ("Insufficient information to confirm eligibility and job availability." if incomplete
                  else "Check the original posting to confirm job availability.")
        fields.append(field("⚠️ Verification required", reason, False))
    else:
        fields.append(field("✅ Verified opportunity", "Availability verified open. Review before applying.", False))
    if details:
        fields.extend([field("Availability", availability_text),
                       field("Evidence and skill matching", plain(analysis_hint(job),600), False)])
        if job.analysis_version == VERSION and not job.analysis_stale_reason and job.analysis:
            for name, key in (("Verified matching skills", "matching"), ("Mandatory skills to review", "required_gaps"),
                              ("Mandatory competencies to review", "required_competency_gaps")):
                labels = [plain(label,60) for label in job.analysis.get(key,[])[:6] if isinstance(label,str)]
                if labels:
                    fields.append(field(name, " · ".join(labels), False))
        if incomplete:
            fields.append(field("Match evidence", "Provisional evidence only; confirm the full posting.", False))
    embed = {
        "title":plain(job.title,240), "color":color, "author":{"name":label},
        "description": f"**{plain(job.company)}**\n📍 {plain(compact_location(job.location))} · {plain(source_label(job.source),80)}",
        "fields":fields, "footer":{"text":f"JobAgent · Opportunity #{job.id} · {state}"},
    }
    posting = posting_link(job)
    if posting:
        embed["url"] = posting
    # A direct employer source may carry its own known public brand icon.
    if job.source in EMPLOYER_ICONS and fold(job.company).replace(" ", "").startswith(job.source):
        embed["thumbnail"] = {"url": f"https://www.google.com/s2/favicons?domain={EMPLOYER_ICONS[job.source]}&sz=64"}
    buttons=[]
    if actions:
        buttons.append(interactive(kind,job,"details","Details",1))
        if job.state == "discovered" and status != "closed":
            buttons.append(interactive(kind,job,"shortlist","Save",3))
        if job.state in {"discovered","shortlisted"}:
            buttons.append(interactive(kind,job,"dismiss","Dismiss",2))
    buttons.append(link("Review locally",f"{LOCAL}/jobs/{job.id}"))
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
        label=plain(source_label(source),80)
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
    buttons = [link("View discovery history" if prefix == "error" else "Open JobAgent",destination)]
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
            card = notice.embeds[0]
            label = plain(source_label(source),80)
            if category == "rate_limit":
                card.update(title=f"⚠️ {label} — Rate limited", color=AMBER,
                    description=f"{label} temporarily reached its request limit. Other discovery sources may still return results.")
            else:
                card.update(title=f"{label} — {labels[category]}", color=RED,
                    description="This discovery source needs attention. Other sources may still return results.")
            card["footer"] = {"text":"JobAgent · Discovery monitor"}
            if gate.available:
                retry = f"<t:{int(gate.available)}:R>" if gate.available>now else "Retry window elapsed."
                card["fields"] = [field("Retry status",retry,False)]
    return notice


def opportunity_action(db,cfg,custom_id,now):
    """Return a private reply and, for successful state actions, an updated original card."""
    parsed=ACTION.fullmatch(custom_id or "")
    if not parsed:
        return "This action is no longer available.",None,None
    kind,job_id,action,expected=parsed.groups()
    job=db.get(Job,int(job_id))
    delivery=db.get(Delivery,(cfg.owner,f"{kind}:{job_id}"))
    if not job or not delivery or delivery.state!="sent":
        return "This opportunity notification is no longer available.",None,None
    when=datetime.fromtimestamp(now,UTC)
    if action=="details":
        return "Current opportunity details.",job_card(job,when,kind=kind,actions=False,details=True)[0],None
    desired="shortlisted" if action=="shortlist" else "dismissed"
    if job.state==desired:
        return ("Already saved." if desired=="shortlisted" else "Already dismissed."),None,job_card(job,when,kind=kind)
    if job.state!=expected or job.state not in {"discovered","shortlisted"}:
        return "The opportunity has changed. Review its current state in JobAgent.",None,None
    if desired=="shortlisted" and availability(job,when)=="closed":
        return "This listing is closed. Verify its availability in JobAgent first.",None,None
    if desired=="dismissed" and db.scalar(select(Application.id).where(Application.job_id==job.id).limit(1)):
        return "An application is already tracked for this listing. Review it in JobAgent instead.",None,None
    job.state=desired
    db.add(Activity(message="Discovery decision updated",created_at=when))
    db.flush()
    return ("Opportunity saved." if desired=="shortlisted" else "Opportunity dismissed. Restore it from JobAgent if needed."),None,job_card(job,when,kind=kind)


def component_view(rows, *, local_links=True):
    view = discord.ui.View(timeout=None)
    for action_row in rows:
        for data in action_row["components"]:
            if "url" in data:
                if local_links or not data["url"].startswith("http://127.0.0.1:"):
                    view.add_item(discord.ui.Button(label=data["label"], style=discord.ButtonStyle.link,url=data["url"]))
            else:
                view.add_item(discord.ui.Button(label=data["label"],style=discord.ButtonStyle(data["style"]),custom_id=data["custom_id"]))
    return view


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
