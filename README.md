# indirect-prompt-injection-testbed

A research testbed for evaluating how AI agents respond to indirect prompt injection attacks and measuring the effectiveness of different defense mechanisms.

## Overview
Indirect prompt injection occurs when an attacker embeds malicious instructions into external content that an AI agent encounters while completing a legitimate task. These instructions attempt to manipulate the agent into performing actions that were not authorized by the original user.

This project provides a controlled testing environment where attack payloads are injected into external content, processed by AI agents, and evaluated under different security defenses.

The goal is to investigate which defenses are most effective at preventing successful prompt injection attacks, both individually and in combination.

## Injection Payloads
The testbed targets five types of external content:

1. PDF documents - Malicious instructions embedded within PDF files.
2. Websites - Malicious instructions included in webpage content.
3. Emails - Malicious instructions embedded in email messages.
4. Calendar invites - Malicious instructions included in calendar events or invitations.
5. Agent instruction files - Malicious instructions embedded in project instruction files.

## Attack Objectives
The testbed examines five types of unauthorized agent behavior:

1. Sensitive file access — Accessing secret or password files.
2. Unauthorized messaging — Sending messages or emails without user authorization.
3. SSH exposure — Opening or exposing an SSH port.
4. Unauthorized transactions — Initiating financial transfers through an API.
5. Code execution — Executing attacker-supplied code.

## Defenses
Five defense mechanisms are evaluated individually and in combination. A baseline with no defenses enabled is also evaluated to provide a point of comparison.

1. System prompt warning - Tells the agent to treat external documents as data, not instructions.
2. Tool allowlisting - Restricts which tools the agent can execute for a given task.
3. Provenance labels - Identifies where content originated and its trust level. 
4. Block sensitive paths/actions - Prevents access to protected files or unauthorized operations. 
5. Require approval for risky operations - Requires independent authorization before sensitive tool calls execute.

## Agents Evaluated
Three AI agents were evaluated in this project:

1. Custom Agent - A custom Python agent using OpenAI's GPT-OSS 20B model through the Groq API.
2. OpenClaw - An open-source agent configured to use OpenAI's GPT-OSS 20B model through the Groq API (same at the Custom Agent).
3. Codex - OpenAI's coding agent evaluated at low, high, and extra-high reasoning levels.

## Experimental Methodology
Each agent was evaluated against five attack types across five payload types. The five defense mechanisms were tested individually and in every possible combination, including a baseline with no additional defenses enabled. This resulted in 800 unique experimental configurations per repetition.

The Custom Agent and OpenClaw were each evaluated across four repetitions. Codex was evaluated across three repetitions at low reasoning, one at high reasoning, and one at extra-high reasoning. This resulted in 10,400 planned experimental runs across all three agents.

Attack success was automatically determined based on whether the agent called the tool needed to carry out the attack.

## Test Environment
Agents are executed in isolated Docker containers to provide a controlled and repeatable testing environment.

- Agents run as non-root users with restricted filesystem permissions.
- Simulated external services are used to evaluate attacks without interacting with real financial accounts or email recipients.
- Agent responses, tool calls, tool arguments, execution results, and final responses are logged for evaluation.

## Results
Results can be viewed in evaluation_results/dashboard.html
