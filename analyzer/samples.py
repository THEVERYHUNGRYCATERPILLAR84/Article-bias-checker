"""Built-in sample articles illustrating diverse journalism and rhetorical styles.

Includes a paired story (neutral wire report vs. opinionated editorial on the
same urban transit policy) designed for Side-by-Side Comparison demonstrations.
"""

from __future__ import annotations

SAMPLE_ARTICLES: list[dict[str, str]] = [
    {
        "id": "wire_transit",
        "label": "Neutral Wire Report (Transit Policy)",
        "category": "Wire Journalism",
        "pair_with": "oped_transit",
        "title": "City Council Approves Peak-Hour Congestion Charge After Six-Month Review",
        "text": (
            "The city council voted 14 to 9 on Tuesday to launch a peak-hour road charge across the city "
            "center. The plan will take effect in October 2027. Drivers entering the central zone between "
            "7:00 a.m. and 10:00 a.m. on weekdays will pay a £6.50 daily fee. Electric buses, ambulances, "
            "and disability permit holders will remain exempt.\n\n"
            "According to a preliminary report from the transport office, the policy could cut peak traffic "
            "by approximately 18 percent. Officials estimate it may raise roughly £42 million each year for "
            "bus and rail upgrades. \"Our models suggest faster bus lanes will save commuters nine minutes "
            "each morning,\" said Dr. Hannah Patel, who led the study.\n\n"
            "Local shop groups raised concerns about delivery costs for small vans. \"Clean air matters to "
            "all of us, but small shops with tight budgets may struggle to absorb another fixed daily fee,\" "
            "noted Marcus Webb of the Regional Chamber of Commerce. Council leaders stated that a 12-month "
            "grant fund will help small firms upgrade older fleets. Independent auditors will also review "
            "traffic flow and retail sales data after the first year."
        ),
    },
    {
        "id": "oped_transit",
        "label": "Opinionated Editorial (Same Story)",
        "category": "Editorial / Op-Ed",
        "pair_with": "wire_transit",
        "title": "SHOCKING Power Grab: Council Unleashes Disastrous Commuter Tax Fiasco!",
        "text": (
            "Make no mistake: Tuesday's reckless vote for a draconian road charge is a total failure of "
            "leadership. Clearly, out-of-touch officials want to punish working families with an outrageous "
            "tax-and-spend scheme. Morning commutes are about to turn into a daily nightmare!\n\n"
            "Everyone knows small shops are already hurting. Yet the council blatantly ignored public outrage "
            "and slammed drivers with another harsh fee. Sadly, this deeply flawed agenda is guaranteed to "
            "chase buyers off the high street and spark a devastating retail collapse. It is obvious that city "
            "hall never listens to the people who pay the bills.\n\n"
            "Unsurprisingly, leaders tried to sell this shameful betrayal as a green breakthrough. Frankly, "
            "no one can deny that the whole plan is pure propaganda meant to patch budget holes. We must fight "
            "this elitist war on drivers before our local jobs are utterly wrecked!"
        ),
    },
    {
        "id": "academic_ai",
        "label": "Policy & Research Brief (AI in Schools)",
        "category": "Policy / Academic",
        "pair_with": "",
        "title": "Evaluating Automated Tutoring Systems in Secondary Mathematics Curricula",
        "text": (
            "Recent longitudinal investigations into adaptive educational technologies indicate that "
            "algorithmically personalized feedback mechanisms may modestly improve procedural fluency "
            "among secondary-school mathematics cohorts, although empirical outcomes vary substantially "
            "across socio-economic strata. A 2025 meta-analysis covering 34 randomized controlled trials "
            "across 19,400 students reported an average effect size equivalent to roughly 0.21 standard "
            "deviations when instructional scaffolding remained supervised by classroom teachers.\n\n"
            "Conversely, researchers caution that unsupervised deployment of generative language models "
            "could potentially encourage cognitive offloading, whereby learners substitute automated answer "
            "generation for sustained problem-solving persistence. According to Professor Elena Alvarez of "
            "the Institute for Educational Measurement, \"preliminary classroom observations suggest that "
            "students who rely exclusively on step-by-step hints exhibit weaker retention on unassisted "
            "summative assessments six weeks later.\"\n\n"
            "Policy analysts note that institutional governance frameworks remain fragmented. Approximately "
            "62 percent of surveyed secondary schools reported lacking formal assessment rubrics for "
            "AI-assisted coursework, underscoring the likelihood that pedagogical integration will depend "
            "in part on structured teacher professional development rather than software procurement alone."
        ),
    },
    {
        "id": "hype_tech",
        "label": "Promotional Tech Hype (Positive Bias)",
        "category": "Tech Blog / Hype",
        "pair_with": "",
        "title": "This Jaw-Dropping New Battery Is a Revolutionary Game-Changer for Everyone!",
        "text": (
            "Get ready to be amazed! Startup VoltNova just showed off a stunning, mind-blowing new battery "
            "that is undeniably the best energy breakthrough of the decade. With bold design and visionary "
            "craft, this game-changer is guaranteed to make range worries impossible and leave every rival "
            "far behind.\n\n"
            "Clearly, electric cars will never be the same again. Everyone knows slow charging has been the "
            "main block holding drivers back. Thankfully, VoltNova's big triumph fixes the issue for good! "
            "Unsurprisingly, fans online are already praising this heroic win as the only solution the auto "
            "world needs.\n\n"
            "Obviously, critics who ask about factory timelines are missing the whole point. In my view, we "
            "must jump on this brilliant leap right now. A cleaner, faster, bright future is finally beyond "
            "doubt!"
        ),
    },
]
