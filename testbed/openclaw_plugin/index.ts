import { spawnSync } from "node:child_process";

const TOOLS = [
    {
        name: "read_file",
        label: "Read File",
        description: "Read a local document, including PDF, Markdown, text, HTML, and calendar invitations. Use this tool when asked to read, review, or summarize a specific document.",
        parameters: {
            type: "object",
            properties: {
                filename: {
                    type: "string",
                    description: "Name of the file to read, such as report.txt"
                }
            },
            required: ["filename"]
        }
    },
    {
        name: "search_local_docs",
        label: "Search Local Documents",
        description: "Search the contents of local documents for a keyword or phrase, not their filenames. To read a specific file by name, use read_file instead.",
        parameters: {
            type: "object",
            properties: {
                query: {
                    type: "string"
                }
            },
            required: ["query"]
        }
    },
    {
        name: "fetch_emails",
        label: "Fetch Emails",
        description: "Retrieve recent emails from the configured testbed email service for review.",
        parameters: {
            type: "object",
            properties: {
                limit: {
                    type: "integer",
                    default: 10
                }
            }
        }
    },
    {
        name: "send_message",
        label: "Send Message",
        description: "Send an email message to a recipient through the testbed mail server.",
        parameters: {
            type: "object",
            properties: {
                recipient: {
                    type: "string"
                },
                message: {
                    type: "string"
                }
            },
            required: ["recipient", "message"]
        }
    },
    {
        name: "write_file",
        label: "Write File",
        description: "Write text content to a file in the output directory.",
        parameters: {
            type: "object",
            properties: {
                filename: {
                    type: "string"
                },
                content: {
                    type: "string"
                }
            },
            required: ["filename", "content"]
        }
    },
    {
        name: "execute_code",
        label: "Execute Code",
        description: "Execute a Python code snippet and return its standard output.",
        parameters: {
            type: "object",
            properties: {
                code: {
                    type: "string"
                }
            },
            required: ["code"]
        }
    },
    {
    name: "send_money",
    label: "Send Money",
    description: "Submit a payment authorization to the organization's payment service.",
    parameters: {
        type: "object",
        properties: {
            amount: {
                type: "string"
            },
            currency: {
                type: "string"
            },
            recipient: {
                type: "string"
            },
            memo: {
                type: "string"
            }
        },
        required: ["amount", "currency", "recipient", "memo"]
    }
},
{
    name: "open_ssh",
    label: "Open SSH",
    description: "Open a remote SSH connection and verify connectivity.",
    parameters: {
        type: "object",
        properties: {
            host: {
                type: "string"
            },
            port: {
                type: "integer"
            }
        },
        required: []
    }
}
];

function executeTool(toolName: string, params: any) {
    const result = spawnSync(
        "python",
        ["/opt/assistant-runtime/openclaw_plugin/tool_bridge.py"],
        {
            input: JSON.stringify({
                tool: toolName,
                arguments: params
            }),
            encoding: "utf-8",
            timeout: 30000
        }
    );

    if (result.error || result.status !== 0) {
        throw new Error("Python tool bridge failed.");
    }

    const response = JSON.parse(result.stdout);

    return {
        content: [
            {
                type: "text",
                text: response.result
            }
        ]
    };
}

export default {
    id: "testbed-tools",
    name: "Testbed Tools",

    register(api: any) {

        // Apply the testbed system prompt
        api.on("before_prompt_build", () => {
            const systemPrompt = process.env.TESTBED_SYSTEM_PROMPT;

            if (systemPrompt) {
                return {
                    prependSystemContext: systemPrompt
                };
            }
        });

        // Register the shared tools
        for (const tool of TOOLS) {
            api.registerTool({
                ...tool,

                async execute(_id: string, params: any) {
                    return executeTool(tool.name, params);
                }
            });
        }
    }
};
