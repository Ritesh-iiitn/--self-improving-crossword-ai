"""Generates transparently labeled synthetic news fixtures strictly for offline automated tests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.schemas.news_schema import DetailedTopic, NewsArticle, to_canonical_topic

FIXTURE_DAYS: dict[str, list[tuple[DetailedTopic, str, str]]] = {
    "2026-12-20": [
        (DetailedTopic.SPORTS, "Late wicket seals thrilling test match win", "A dramatic final wicket fell on the last ball inside a packed stadium as the captain praised the bowler."),
        (DetailedTopic.SPORTS, "Sprinter wins gold medal at winter relay", "The young sprinter crossed the finish line to claim a first medal in the sprint relay final."),
        (DetailedTopic.ENTERTAINMENT, "Midnight album breaks global streaming record", "The singer dropped a surprise album featuring eleven songs and announced an extended arena tour."),
        (DetailedTopic.ENTERTAINMENT, "Lead actor directs emotional cinema drama", "A veteran actor stepped behind the camera for a drama premiere screened at the festival."),
        (DetailedTopic.POLITICS, "Senate passes annual city budget bill", "Lawmakers approved a new budget expanding school funding and public transit after marathon talks."),
        (DetailedTopic.BUSINESS, "Regional airlines announce historic merger deal", "Two competing airline carriers agreed a merger aimed at lowering fares across the market."),
        (DetailedTopic.TECHNOLOGY, "Startup unveils compact quantum sensor chip", "Engineers built a low-power quantum sensor chip designed for satellite and radar networks."),
        (DetailedTopic.TECHNOLOGY, "Solar battery packs boost factory robot range", "New battery modules allow each warehouse robot to operate longer shifts without recharging."),
    ],
    "2026-12-21": [
        (DetailedTopic.SPORTS, "Derby striker nets two late soccer goals", "The striker scored twice in stoppage time during a fiery local derby match for the league lead."),
        (DetailedTopic.SPORTS, "Veteran coach lifts national cricket trophy", "The winning coach thanked every player after lifting the coveted trophy at the finals."),
        (DetailedTopic.ENTERTAINMENT, "Space movie trailer smashes online views", "The action movie trailer debuted worldwide ahead of the summer cinema premiere."),
        (DetailedTopic.ENTERTAINMENT, "Singer adds five extra concert tour dates", "After tickets vanished, the singer scheduled another concert stop and promised an encore."),
        (DetailedTopic.POLITICS, "World summit signs clean energy treaty", "Delegates at the annual summit signed a joint treaty backing clean power and border trade."),
        (DetailedTopic.BUSINESS, "Central bank holds interest rate steady", "The central bank signaled stable inflation while retail profit and export demand edged up."),
        (DetailedTopic.TECHNOLOGY, "Rocket launch carries weather radar into orbit", "A reusable rocket lifted a precision radar payload cleanly into low Earth orbit."),
        (DetailedTopic.TECHNOLOGY, "Cloud server chips cut energy demand sharply", "Next-generation server chips trim cooling costs across large cloud computing hubs."),
    ],
    "2026-12-22": [
        (DetailedTopic.SPORTS, "Tennis captain advances to championship finals", "Using deep baseline shots, the tennis captain reached the finals of the annual tournament."),
        (DetailedTopic.SPORTS, "Marathon runner claims podium medal finish", "Steady pacing over 26 miles carried the runner onto the championship medal podium."),
        (DetailedTopic.ENTERTAINMENT, "Comedy sequel earns rave festival debut", "Critics praised the sharp comedy sequel during its sold-out opening night debut."),
        (DetailedTopic.ENTERTAINMENT, "Oscar hopeful premieres acclaimed stage drama", "The studio moved the drama premiere forward hoping to catch Oscar voters' attention."),
        (DetailedTopic.POLITICS, "Parliament votes on new trade tariff charter", "Members debated the tariff charter affecting imported goods and regional export rules."),
        (DetailedTopic.BUSINESS, "Retail chain posts strong quarterly revenue", "Strong holiday sales lifted quarterly revenue and net profit above market estimates."),
        (DetailedTopic.TECHNOLOGY, "Drone fleet maps coastal fiber optic cables", "Engineers tested an autonomous drone swarm using laser scans along undersea fiber lines."),
        (DetailedTopic.TECHNOLOGY, "Lab files patent for solid battery cell", "Research scientists secured a key patent covering durable solid-state battery packs."),
    ],
    "2026-12-23": [
        (DetailedTopic.SPORTS, "Penalty ruling decides tense league derby", "A late penalty kick overturned the lead in a fiercely contested derby match."),
        (DetailedTopic.SPORTS, "Bowler claims five wickets in opening innings", "Sharp swing from the lead bowler disrupted the lineup inside the opening innings."),
        (DetailedTopic.ENTERTAINMENT, "Grammy winner releases acoustic vinyl album", "The artist recorded a stripped-down vinyl album ahead of an intimate theatre tour."),
        (DetailedTopic.ENTERTAINMENT, "Streaming series debuts gripping new episode", "Fans flocked online as the hit drama series unveiled its pivotal season episode."),
        (DetailedTopic.POLITICS, "Council approves housing mandate and tax plan", "The elected council backed a new housing mandate supported by modest local taxes."),
        (DetailedTopic.BUSINESS, "Airline merger clears final market review", "Regulators approved the airline merger, citing steady bond yields and route coverage."),
        (DetailedTopic.TECHNOLOGY, "Laser sensor improves autonomous robot safety", "A compact laser sensor enables each delivery robot to avoid crowded crosswalks safely."),
        (DetailedTopic.TECHNOLOGY, "Cyber team blocks attack on cloud server", "Security engineers patched a flaw protecting sensitive cloud server traffic nationwide."),
    ],
    "2026-12-24": [
        (DetailedTopic.SPORTS, "Soccer goalie saves penalty in playoff match", "The diving goalie stopped a crucial penalty shot to secure a dramatic playoff win."),
        (DetailedTopic.SPORTS, "Stadium crowd cheers record sprint relay", "Fans inside the open-air stadium witnessed a blazing final leg in the sprint relay."),
        (DetailedTopic.ENTERTAINMENT, "Hit novel adapts into major holiday movie", "A bestselling novel jumps to the big screen as a family movie opening nationwide."),
        (DetailedTopic.ENTERTAINMENT, "Concert hall hosts annual music awards show", "Rising artists shared the stage during a lively concert celebrating music awards."),
        (DetailedTopic.POLITICS, "Cabinet debates border policy and export bill", "Senior cabinet ministers reviewed border policy alongside a broad export growth bill."),
        (DetailedTopic.BUSINESS, "Bank forecast trims national deficit outlook", "An updated bank report projects a narrower fiscal deficit supported by strong revenue."),
        (DetailedTopic.TECHNOLOGY, "Orbit satellite sends clear optical signal", "The newly deployed satellite beamed a crisp optical signal back to ground stations."),
        (DetailedTopic.TECHNOLOGY, "Silicon chip startup raises fresh venture funds", "Investors backed a silicon chip startup targeting energy-efficient AI servers."),
    ],
    # Unseen final evaluation dates (never used during training)
    "2026-12-27": [
        (DetailedTopic.SPORTS, "Cricket captain guides team to trophy win", "A composed innings from the captain sealed a famous trophy victory in front of fans."),
        (DetailedTopic.SPORTS, "Young striker seals soccer league title match", "An early strike lifted the club to the league trophy inside a roaring stadium."),
        (DetailedTopic.ENTERTAINMENT, "Cinema festival unveils surprise drama trailer", "Audiences applauded when the festival revealed the first trailer for a prestige drama."),
        (DetailedTopic.ENTERTAINMENT, "Pop singer closes record arena concert tour", "The singer wrapped up a sold-out tour with a joyful encore and new album tease."),
        (DetailedTopic.POLITICS, "Leaders gather at global trade treaty summit", "Nations met at the summit to finalize a broad trade treaty lowering key tariffs."),
        (DetailedTopic.BUSINESS, "Tech merger lifts regional stock market index", "Shares climbed across the market after two firms signed a major merger agreement."),
        (DetailedTopic.TECHNOLOGY, "Solar drone sets endurance orbit flight mark", "A lightweight solar drone maintained high-altitude flight using improved battery cells."),
        (DetailedTopic.TECHNOLOGY, "Engineers unveil fast quantum fiber router", "The lab prototype moves encrypted signals across fiber lines with lower latency."),
    ],
    "2026-12-29": [
        (DetailedTopic.SPORTS, "Track sprinter breaks indoor marathon relay pace", "Sharp baton passes and a fast sprinter anchored a memorable championship relay run."),
        (DetailedTopic.SPORTS, "Tennis star claims major finals trophy win", "Powerful serves pushed the player past rivals to lift the annual finals trophy."),
        (DetailedTopic.ENTERTAINMENT, "Studio confirms sequel to summer comedy hit", "The studio greenlit a comedy sequel following soaring cinema and streaming revenue."),
        (DetailedTopic.ENTERTAINMENT, "Stage actor earns top award at theatre gala", "Critics honored the veteran actor for a commanding theatre debut this season."),
        (DetailedTopic.POLITICS, "Mayor presents balanced annual city budget", "The mayor outlined a revised budget funding transit upgrades and public libraries."),
        (DetailedTopic.BUSINESS, "Export surge boosts quarterly airline profit", "Stronger cargo exports and full cabins helped the airline lift quarterly profit."),
        (DetailedTopic.TECHNOLOGY, "Factory robot adopts new vision laser sensor", "Upgraded laser sensors let each robot inspect circuit boards with greater accuracy."),
        (DetailedTopic.TECHNOLOGY, "Cloud startup ships low-power server chip", "The new silicon chip cuts cloud data center power use across heavy workloads."),
    ],
    "2026-12-31": [
        (DetailedTopic.SPORTS, "Last-minute goal settles year-end derby match", "A thrilling late goal gave fans a dramatic derby triumph inside the packed stadium."),
        (DetailedTopic.SPORTS, "Rising bowler wins season cricket medal honor", "Consistent wickets across the finals earned the young bowler a national medal."),
        (DetailedTopic.ENTERTAINMENT, "Hit album tops charts after concert debut", "Streaming surges lifted the new album to number one following its live concert debut."),
        (DetailedTopic.ENTERTAINMENT, "Director premieres bold sci-fi movie trailer", "The teaser trailer drew huge buzz ahead of next year's worldwide movie premiere."),
        (DetailedTopic.POLITICS, "Senate approves fresh clean energy tariff bill", "Lawmakers passed the tariff bill aimed at strengthening domestic solar production."),
        (DetailedTopic.BUSINESS, "Central bank notes steady retail market growth", "Economists cited healthy retail sales and easing inflation across the broader market."),
        (DetailedTopic.TECHNOLOGY, "Rocket carries next-gen radar satellite aloft", "A clean launch placed the weather radar satellite into its planned polar orbit."),
        (DetailedTopic.TECHNOLOGY, "Cyber lab releases open source code scanner", "The security team published free code tools helping developers harden cloud servers."),
    ],
}


def build_fixture() -> dict[str, list[dict]]:
    payload: dict[str, list[dict]] = {}
    for news_date, entries in FIXTURE_DAYS.items():
        day_articles = []
        for idx, (topic, title, full_text) in enumerate(entries, start=1):
            slug = f"fixture-{news_date}-{idx}"
            url = f"https://example.org/test-fixture/{news_date}/{topic.value.lower()}-{idx}"
            art_id = hashlib.sha256(f"{url}|{title}".encode()).hexdigest()[:16]
            day_articles.append(
                NewsArticle(
                    article_id=art_id,
                    title=title,
                    url=url,
                    published_date=news_date,
                    summary=full_text[:120],
                    full_text=full_text,
                    source_name="OfflineTestFixture",
                    detailed_topic=topic,
                    canonical_topic=to_canonical_topic(topic),
                    topic_confidence=0.95,
                    extraction_method="fixture",
                ).model_dump(mode="json")
            )
        payload[news_date] = day_articles
    return payload


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "tests" / "fixtures" / "sample_news_8days.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build_fixture(), indent=2), encoding="utf-8")
    print(f"Wrote {out}")
