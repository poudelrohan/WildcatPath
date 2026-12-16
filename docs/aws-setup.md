# AWS setup walkthrough (Phase 0.5)

Do these in order. Parts A–B are one-time clicking and installing. Part C is your first infrastructure-as-code loop. Part D is how the code will be organized.

> Rule from here on: the console is for **setup and looking**. Every resource the app uses gets created with CDK.

---

## Part A: In the AWS console (about 1 hour, one time)

### A1. Lock down the root user
The email + password you signed up with is the **root user**. It can do anything, including close the account. Use it only for this part, then almost never again.

- [ ] Top-right menu → **Security credentials** → **Assign MFA device**. Use an authenticator app (or a passkey).
- [ ] On the same page, confirm there are **no access keys** for root. Never create one.
- [ ] Use a strong, unique password, saved in a password manager.

### A2. Know which plan you're on
Since mid-2025, new AWS accounts pick a **Free plan** (sign-up credits, time-limited, some services restricted) or a **Paid plan** (pay as you go, and credits still apply).
- [ ] Open **Billing and Cost Management → Credits** and write down how many credits you have and when they expire.
- [ ] If a service later says "not available on the Free plan", upgrading to Paid keeps your remaining credits. Do it only when you need to, and only once budgets (A3) are set.

### A3. Billing guardrails (most important step)
In **Billing and Cost Management**:
- [ ] **Budgets → Create budget → "Zero spend budget"** template. It emails you the moment anything costs a cent beyond credits.
- [ ] Create a second **Monthly cost budget** of **$10** with alerts at 50%, 80%, and 100% of actual spend, plus 100% of *forecasted* spend.
- [ ] **Cost Anomaly Detection → Create monitor** (AWS services, daily email summary).
- [ ] **Billing preferences:** turn on **Free Tier usage alerts**.
- [ ] Confirm the alert emails actually arrive (check spam).

> AWS does **not** stop spending when a budget is hit. Budgets only warn you. Reacting is your job.

### A3b. Earn the extra $100 in Free Tier credits (Free plan)
New accounts get **$100 at sign-up** plus **$20 for each of five activities**, listed in the **Explore AWS** widget on the Console Home page. Do them in the console (the widget walks you through each), within your first 6 months. Credits can take up to ~30 minutes to show under **Billing → Credits**.

| Activity | Cost-safe way to do it | Clean up |
|---|---|---|
| Set up a budget in AWS Budgets | You did this in A3. Check whether the widget already counted it. | Keep it |
| Use a foundation model in the Amazon Bedrock playground | One short prompt. You need this for A6 anyway. | Nothing |
| Build a web app with AWS Lambda | Follow the widget's tutorial (function + function URL). | Delete the function, or keep it as practice |
| Launch an EC2 instance | A free-tier-eligible type (`t3.micro`/`t4g.micro`), default VPC, no Elastic IP. | **Terminate** it (not just stop), and check that its EBS volume is gone |
| Create a database in Amazon RDS (Aurora) | Smallest free-tier option the wizard offers; no Multi-AZ. | **Delete** it, untick "final snapshot", and delete leftover snapshots |

Before finishing: open the **EC2** and **RDS** consoles once more and confirm nothing is running. These two are exactly the "bills while idle" services this project avoids.

### A4. Pick one region
- [ ] Top-right region picker → **US East (N. Virginia) `us-east-1`**. Use it for everything.
- Why: newest services (S3 Vectors, the most Bedrock models) show up here first. Resources in other regions are easy to forget, and forgotten resources are how surprise bills happen.

### A5. Make your daily-use identity: an IAM admin user (no access keys)

> ⚠️ **Free plan accounts: do NOT enable IAM Identity Center or AWS Organizations.** Enabling Identity Center (organization instance) creates an Organization. On the Free plan that **auto-upgrades the account to Paid, expires your Free Tier credits immediately, and makes you ineligible to earn more.** (An earlier version of this guide said to enable it. That was wrong for Free plan accounts.) Revisit Identity Center only after you've upgraded to Paid and used up the credits.

- [ ] **IAM → Users → Create user:** username like `rohan-admin`, tick **Provide console access**.
- [ ] Attach the **`AdministratorAccess`** policy (directly, or via a group named `admins`).
- [ ] Sign in as this user (note the account sign-in URL IAM shows you) and **register MFA** for it.
- [ ] **Do not create access keys** for it. For the CLI you'll use `aws login` (Part B2), which reuses your console sign-in and hands out short-lived credentials.
- [ ] In the root account's **Account** page, turn on *"IAM user and role access to Billing information"* so your admin user can see costs.

Admin is fine for a solo learning account. Later (Phase 9) you'll write narrow roles for CI, and that's where least privilege gets real.

### A6. Bedrock: check what models you can use
Sign in through the access portal. Then go to **Amazon Bedrock → Model catalog** in `us-east-1`:
- [ ] Find the **Anthropic Claude** models. The first time you use Anthropic models, AWS asks for a short **use-case form** (describe it honestly: "student project, Q&A over public university pages"). Approval is usually quick.
- [ ] Note the **model IDs and inference profile IDs** (often prefixed `us.`; that means cross-region inference) for a Haiku model and a Sonnet model. You'll put these in config later.
- [ ] Find **Amazon Titan Text Embeddings V2** (or another embedding model) and note its ID.
- [ ] Open the **Playground / Chat**, pick a Claude model, and ask it one question. It costs a fraction of a cent, and proves access works.
- [ ] On the **Bedrock pricing page**, write the real per-token prices for those models into `docs/COST.md`.

> Notice: with Bedrock there's **no Anthropic API key**. Your code's IAM role is the permission. That's one less secret to manage.

### A7. Things to just *look at* (not create)
- **CloudTrail → Event history:** a free, 90-day log of every API call in the account. Look at it after Part C to see your own `cdk deploy`.
- **Cost Explorer:** check it weekly. It takes about 24 hours to show data.

### Do NOT create from the console
NAT Gateways, OpenSearch Serverless collections, Bedrock Knowledge Bases using "quick create", RDS/Aurora, EC2 instances, Kendra. These bill around the clock even when idle. See the cost traps table in [COST.md](COST.md).

---

## Part B: On your Mac (about 30 min)

### B1. Install tools
| Tool | Why | Install |
|---|---|---|
| AWS CLI v2 | talk to AWS from the terminal | `brew install awscli` |
| Node.js (LTS) | the CDK CLI is an npm package | `brew install node` |
| AWS CDK CLI | deploy infrastructure | `npm install -g aws-cdk` |
| Python 3.12+ | your Lambdas and CDK app | `brew install python@3.12` (or `uv`) |
| git + GitHub account | version control | probably already have |
| Docker Desktop | *later*: bundling Lambda dependencies | skip for now |

Check: `aws --version`, `cdk --version`, `python3 --version`.

### B2. Connect the CLI with your console sign-in
Make sure your CLI is recent (`brew upgrade awscli`; `aws login` needs a late-2025 or newer v2). Then, every day you work:
```bash
aws login --profile wildcatpath-dev
```
It opens the browser, you sign in as `rohan-admin` (with MFA), and the CLI gets temporary credentials. The first time, set the region to `us-east-1` when asked (or run `aws configure set region us-east-1 --profile wildcatpath-dev`).

Then:
```bash
export AWS_PROFILE=wildcatpath-dev
```
```bash
aws sts get-caller-identity
```
That last command answers "who am I?". If it prints your account ID and `user/rohan-admin`, you're connected. No long-lived keys are stored on disk; the login expires on its own.

### B3. Bootstrap CDK (once per account + region)
```bash
cdk bootstrap aws://YOUR_ACCOUNT_ID/us-east-1
```
This deploys a `CDKToolkit` CloudFormation stack: an S3 bucket and an ECR repo for deployment assets, plus IAM roles CDK uses to deploy. Go look at it in the **CloudFormation** console. Costs are close to zero.

### B4. Git
- [ ] `git init` in `WildcatPath/`, and add a `.gitignore` with at least: `.venv/`, `__pycache__/`, `cdk.out/`, `.env`, `node_modules/`, `.DS_Store`.
- [ ] Create the GitHub repo and push the docs.

---

## Part C: Your first CDK stack (the hello-world loop)

Goal: learn **write → synth → diff → deploy → inspect → destroy** before any real app code.

1. `mkdir infra && cd infra && cdk init app --language python`, then activate the venv it creates and `pip install -r requirements.txt`.
2. In the generated stack, add **one S3 bucket**. Look up these properties in the CDK docs for `aws_s3.Bucket` and decide on each one yourself:
   - block all public access
   - enforce SSL
   - versioning
   - a **removal policy** + auto-delete objects, so `cdk destroy` really cleans up. (Ask yourself: why would you *not* want this on the real data bucket?)
   - a `project=wildcatpath` tag (hint: `Tags.of(...)`)
3. `cdk synth`: read the CloudFormation YAML it generates. Find your bucket in it. That YAML is what actually gets deployed.
4. `cdk diff`, then `cdk deploy`. Watch the stack appear in CloudFormation and the bucket appear in S3. Upload a file by hand.
5. Change one property, run `cdk diff` again, and read what it says will change.
6. `cdk destroy`. Confirm the bucket is gone.

**Questions to answer in your notes** (good interview material):
- What's the difference between CDK and CloudFormation?
- What does `cdk bootstrap` create, and why does CDK need it?
- What happens to the bucket's data if you delete the stack with the default removal policy?

**Phase 0.5 is done when** you can do this loop from memory, and the budget alert email is confirmed.

---

## Part D: How the code will be organized

One repository ("monorepo"), with infrastructure and application code side by side:

```
WildcatPath/
├── infra/                     # CDK app (Python): the "what exists in AWS"
│   ├── app.py                 # wires stacks together, picks env (dev/prod)
│   └── stacks/
│       ├── storage_stack.py   # S3 buckets, DynamoDB tables   (stateful, RETAIN)
│       ├── ingestion_stack.py # Step Functions crawler, SQS, processing Lambdas
│       ├── search_stack.py    # S3 Vectors index, embedding config
│       ├── api_stack.py       # Cognito, API Gateway, chat Lambda
│       └── monitoring_stack.py# CloudWatch dashboards, alarms
│
├── core/                      # pure Python package: the "brains", no AWS calls
│   └── wildcatpath_core/
│       ├── urls.py            # which URLs to crawl, robots rules, URL → S3 key
│       ├── clean.py           # HTML → clean text/Markdown
│       ├── chunk.py           # split by headings, attach metadata
│       ├── prompts.py         # system prompt, citation formatting
│       └── requirements.py    # degree-requirement models + progress math (Phase 8)
│
├── functions/                 # Lambda handlers: thin glue, one folder each
│   ├── fetch_page/handler.py
│   ├── process_document/handler.py
│   ├── chunk_and_embed/handler.py
│   └── chat/handler.py
│
├── web/                       # Next.js frontend (Phase 7)
├── tests/
│   ├── unit/                  # test core/ with saved HTML fixtures, no AWS needed
│   └── integration/           # hit the real dev stack
├── evals/                     # your 20–30 questions + expected sources, and a runner
├── scripts/                   # one-off local tools
├── docs/
└── .github/workflows/         # CI: tests on PR, cdk deploy on merge (Phase 9)
```

### The three ideas behind this layout
1. **Thin handlers, thick core.** A Lambda handler only does three things: unpack the event, call a function in `core/`, and write the result to AWS. All the hard logic (cleaning, chunking, prompt building, progress math) lives in `core/` and never imports `boto3`. So you can unit-test it in milliseconds with a saved HTML file, no AWS required. This is the "ports and adapters" idea, and it's the single most valuable habit in this project.
2. **Stacks split by lifecycle.** Stateful things (buckets, tables) live in their own stack with `RETAIN`, so redeploying or deleting the compute stacks can never wipe your data.
3. **Config isn't code.** Model IDs, crawl delay, and the region live in CDK context / SSM Parameter Store, not hard-coded in handlers. Swapping Haiku for Sonnet then becomes a config change.

You'll grow into this layout. For Phase 3 you need only `infra/` (storage + ingestion stacks), `core/urls.py` + `clean.py`, one `fetch_page` handler, and `tests/unit/`.

---

## After this: what's next
1. Finish Phase 1 in [ROADMAP.md](ROADMAP.md): pick your MVP major, write 20–30 real questions with source URLs.
2. Phase 2: draw the final diagram, list DynamoDB access patterns, write your first ADRs (e.g. "S3 Vectors vs Aurora pgvector").
3. Phase 3: the crawler, starting with the `storage_stack` you basically already built in Part C.
