<img src="assets/logo.svg" alt="andaaz se" width="220">

# PR/FAQ — Andaaz Se

*Working backwards: the press release we wrote before building, followed by the questions we expect.*

---

## Press release

**NEW DELHI, December 20, 2026: Andaaz Se turns family cooking videos into recipes you can actually follow.**

*Film Dadi explaining her winter gajar ka halwa. A minute later you have a measured, printable recipe card, in English or Hindi, read aloud step by step and ready to share with the family.*

Every Indian family has a recipe that lives only in someone's hands. When you ask for it, you hear *thoda sa ghee*, *ek chutki namak*, *andaaz se*. Families have started filming these moments, but a video doesn't tell a first-time cook how much "a little" is, or when "until the colour changes" has arrived.

Andaaz Se listens and watches at the same time. Amazon Transcribe captures what the cook says, even when she switches between Hindi and English mid-sentence. A vision model reads her hands and utensils every two seconds. An AI agent built with Strands Agents lines the two up and turns each vague phrase into a measurable amount, such as *thoda ghee → about 2 tbsp*. It shows how confident it is and the exact moment in the video that justifies it. Amazon Translate produces a Hindi card for the elders, Amazon Polly reads each step aloud, and a private Amazon S3 link sends the card to the family WhatsApp group.

“My Dadi has made gajar halwa every December for fifty years and never once measured anything,” said a member of the team. “Now my cousins in three cities can make hers, not just any halwa from the internet.”

Andaaz Se is open source. To get started, open the app, drop in a cooking video and watch the recipe arrive.

---

## Customer FAQ

**Who is it for?**
Young people living away from home who want *their family's* version of a dish, and the elders who want their recipes to outlive them.

**Does the cook have to actually cook on camera?**
No. Most of our test videos are the cook sitting and explaining, holding up a katori or showing a pinch with her fingers. Andaaz Se reads those gestures.

**What if Andaaz Se gets an amount wrong?**
Every amount shows its confidence: **SURE**, **LIKELY** or **CHECK**. One tap plays the exact moment in the video, so you can judge for yourself. It never hides uncertainty.

**Which languages are supported?**
Speech in Hindi, English or a mix of both. The recipe card is available in English and Hindi.

**Is my family's video private?**
Yes. Media is stored in a private Amazon S3 bucket with all public access blocked. Sharing creates a link to one recipe card that expires after 7 days.

**Can I cook for more people than the video?**
Yes. The servings control rescales every amount, in kitchen units, from 1 to 30, and the PDF follows.

## Internal FAQ

**Why not just ask an LLM for a gajar halwa recipe?**
Because that gives you *a* recipe, not *hers*. Our tenet is *never invent*: every amount is grounded in what was said or shown, with evidence.

**Why a pipeline rather than one multimodal call?**
Timestamps, evidence, cost and reliability. Separate stages give each claim a timestamp and are cached, so re-running the reasoning doesn't pay for transcription or vision again (see [Technical design §12](TECHNICAL_DESIGN.md#12-alternatives-considered)).

**What does a recipe cost to produce?**
About $0.30 for a 5-minute video, paid once. Everything after that is served from cache ([§8](TECHNICAL_DESIGN.md#8-cost-model)).

**What was hard?**
Hinglish transcription, which Transcribe's multi-language identification solved. Amounts that exist only in gestures, which we handle with physical anchors and `look_closer`. And Bedrock access on new accounts: Strands' model-agnostic design let us switch providers with one setting.

**What's next?**
A family cookbook across many videos, a serverless Step Functions pipeline, Cognito family accounts, and Bedrock Guardrails ([§11](TECHNICAL_DESIGN.md#11-scaling-to-production)).
