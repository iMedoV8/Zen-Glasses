# Quick test "Cloud provider"

> **In short.** Part 1 compares the **data terms** of the two free tiers named in Decision 13 (cloud only on request), read on 2 December 2026, before any request was sent. **Gemini's free tier lets Google staff read what we send and use it to improve Google's products**, and Google asks people not to send personal information. **Groq keeps no request data by default and never trains on customer data.** Our requests contain the wearer's voice and the names of people they know, so the coordinator recommends **Groq**. The team lead chooses. Part 2 (answer times, command accuracy and speech mistakes on the 10 demo commands) runs only after the choice and a key, and is **not measured yet**.
>
> **Who reads it:** the team lead, before choosing the provider for tasks 308 and 309.

## Part 1: terms and limits (no requests sent)

| | Gemini API, free tier ("Unpaid Services") | Groq, free tier |
|---|---|---|
| Human review | "Human reviewers may read, annotate, and process your API input and output" (Google says the data is first separated from the account) | Not described for normal requests |
| Used to improve the provider's products | Yes, for unpaid use. **Exception:** in the EEA, Switzerland and the UK, the paid-service terms apply to unpaid quota too | No: "Groq is not permitted to use Inputs or Outputs for training or fine-tuning any AI Model Services or other models", unless the customer allows it (Services Agreement, section 4.2) |
| Kept after the request | Not stated for unpaid use beyond the above | Not kept by default. Kept up to 30 days only for troubleshooting or suspected abuse, and you can turn that off ("Zero Data Retention" in Data Controls). Usage metadata without inputs or outputs is kept |
| Their advice | "Do not submit sensitive, confidential, or personal information to the Unpaid Services" | — |
| Where it is stored | — | Google Cloud buckets in the United States |
| Speech to text | Yes (audio understanding; a separate transcription model) | Yes, Whisper large v3 and v3 turbo. Free tier: files up to 25 MB |
| Language model that picks a command (tool calling) | Yes | Yes (for example Llama 3.3 70B and Qwen 3.8 27B) |
| Vision model, for task 309 | Yes | Yes (for example Qwen 3.8 27B, with image input) |
| Free limits | Changed several times in 2026. Forum reports range from about 20 to 500 requests a day depending on the model. **Not confirmed on the official page** | Shown on each account's limits page. The public pages we found are old and disagree. **Not confirmed** |

**What this means for us.**
- Each voice command sends the wearer's recorded voice.
- Memory answers send the name of a person the wearer taught.
- `RULES.md` says the provider is used only after its data terms are read and written down.

Gemini's own advice is not to send personal information on the free tier. Groq's default (nothing kept, never used for training) fits our privacy rules better. With Groq, the team lead should also turn on Zero Data Retention in Data Controls, so even troubleshooting logs are not kept.

**What we don't know yet:** the free limits per minute and per day. The team lead reads them on the chosen provider's limits page after creating the key. Our use is small: one request per command, and one to two more for speech and memory answers.

## Part 2: measured (after the choice)

Not run yet. It will send 10 typed demo commands with our command list and check the chosen command, and send the team lead's own 10 recorded demo commands to speech-to-text and count the word mistakes. It records the middle and slowest answer times. The recordings are deleted afterwards and never committed.

## Sources

- [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms)
- [Gemini API: data logging and sharing](https://ai.google.dev/gemini-api/docs/logs-policy)
- [Gemini API: abuse monitoring](https://ai.google.dev/gemini-api/docs/usage-policies)
- [Gemini audio understanding](https://ai.google.dev/gemini-api/docs/generate-content/audio)
- [Gemini Developer API pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Groq: Your Data in GroqCloud](https://console.groq.com/docs/your-data)
- [Groq Services Agreement](https://console.groq.com/docs/legal/services-agreement)
- [Groq rate limits](https://console.groq.com/docs/rate-limits)
- [Groq speech to text](https://console.groq.com/docs/speech-to-text)
- [Groq tool use](https://console.groq.com/docs/tool-use/overview)
- [Groq images and vision](https://console.groq.com/docs/vision)
