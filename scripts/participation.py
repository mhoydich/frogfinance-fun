from email.utils import format_datetime
from xml.etree import ElementTree as ET
from returning import utc, brief


def participation_feed(editions, site):
    """One item per change, keyed to the daily edition. A correction reuses its GUID."""
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "Frog Finance · Who came back?"
    ET.SubElement(channel, "link").text = site + "/return/#daily"
    ET.SubElement(channel, "description").text = (
        "Outside buyer addresses across four Tezos collections. Updates when the number buying, "
        "returning or buying across collections changes. Two consecutive 28-day windows.")
    ET.SubElement(channel, "atom:link", {"xmlns:atom":"http://www.w3.org/2005/Atom",
        "href": site + "/daily/return.xml", "rel":"self", "type":"application/rss+xml"})
    changes, previous = [], None
    for day, stats in sorted(editions.items()):
        key = tuple(stats[k] for k in ("addresses", "returning", "multiple_sets"))
        if key == previous:
            continue
        a, r, m = key
        title = f"{a} buying · {r} returning · {m} across collections"
        note = (f"Previously {previous[0]} buying, {previous[1]} returning and {previous[2]} across collections. "
                if previous else "Opening count. ")
        item = ET.Element("item")
        ET.SubElement(item, "title").text = title
        ET.SubElement(item, "link").text = site + ("/daily/" + day + "/#returning" if previous else "/return/#daily")
        ET.SubElement(item, "guid", isPermaLink="false").text = site + "/daily/" + day + "/return.json"
        ET.SubElement(item, "pubDate").text = format_datetime(utc(stats["through_inclusive"]))
        ET.SubElement(item, "description").text = (
            note + brief(stats) + " Counts can change as older purchases leave the window. "
            "Office Noun publishes Frog Finance and holds works in these collections. "
            f"Receipts at {site}/daily/{day}/return.json")
        changes.append(item)
        previous = key
    channel.extend(reversed(changes[-60:]))
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
