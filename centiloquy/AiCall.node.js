import { RuntimeError } from "../../workflowErrors.js";


const SETU_API_BASE_URL = "https://ai1.strategicerpcloud.com";

export class AiCall {
  spec = {
    group: [],
    displayName: "AiCall",
    name: "AiCall",
    logo: "logos/setu.svg",
    description: "Integrate with the Setu API",
    properties: [
      {
        fieldType: "select",
        fieldUuid: "d3b1f2a4-1111-4c00-8a00-111111111111",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Resource",
          identifier: "resource",
          defaultValue: "call",
          explanation: "",
          mandatory: true,
        },
        choices: [
          {
            label: "Call",
            value: "call",
            explanation: "Create outbound calls",
            choiceUuid: "d3b1f2a4-2222-4c00-8a00-222222222222",
          },
        ],
      },
      {
        fieldType: "select",
        fieldUuid: "d3b1f2a4-3333-4c00-8a00-333333333333",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Operation",
          identifier: "operation",
          defaultValue: "create_outbound_call",
          explanation: "",
          mandatory: true,
          displayOptions: {
            show: {
              resource: ["call"],
            },
          },
        },
        choices: [
          {
            label: "Create Outbound Call",
            value: "create_outbound_call",
            explanation: "Trigger an outbound call to a phone number",
            choiceUuid: "d3b1f2a4-4444-4c00-8a00-444444444444",
          },
        ],
      },
      {
        fieldType: "text",
        fieldUuid: "d3b1f2a4-5555-4c00-8a00-555555555555",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Number",
          identifier: "number",
          defaultValue: "",
          explanation: "Phone number to call, in E.164 format (e.g. +919876543210)",
          mandatory: true,
          displayOptions: {
            show: {
              resource: ["call"],
              operation: ["create_outbound_call"],
            },
          },
        },
      },
      {
        fieldType: "textarea",
        fieldUuid: "d3b1f2a4-6666-4c00-8a00-666666666666",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Prompt",
          identifier: "prompt",
          defaultValue: "",
          explanation: "System prompt describing how the agent should behave on the call",
          mandatory: true,
          displayOptions: {
            show: {
              resource: ["call"],
              operation: ["create_outbound_call"],
            },
          },
        },
      },
      {
        fieldType: "text",
        fieldUuid: "d3b1f2a4-7777-4c00-8a00-777777777777",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Agent ID",
          identifier: "agent_id",
          defaultValue: "",
          explanation: "Identifier of the agent that should handle the call",
          mandatory: true,
          displayOptions: {
            show: {
              resource: ["call"],
              operation: ["create_outbound_call"],
            },
          },
        },
      },
      {
        fieldType: "text",
        fieldUuid: "d3b1f2a4-8888-4c00-8a00-888888888888",
        fieldMeta: {
          fieldDataTypes: ["string"],
          label: "Webhook URL",
          identifier: "webhook_url",
          defaultValue: "",
          explanation: "URL that will receive call status/event webhooks",
          mandatory: true,
          displayOptions: {
            show: {
              resource: ["call"],
              operation: ["create_outbound_call"],
            },
          },
        },
      },
    ],
  };

  async execute() {
    const items = this.getInputData();
    const returnData = [];
    const length = items.length;

    for (let i = 0; i < length; i++) {
      try {
        const resource = this.getFieldParameter("resource", 0);
        const operation = this.getFieldParameter("operation", 0);

        if (resource === "call" && operation === "create_outbound_call") {
          const number = this.getFieldParameter("number", 0);
          const prompt = this.getFieldParameter("prompt", 0);
          const agentId = this.getFieldParameter("agent_id", 0);
          const webhookUrl = this.getFieldParameter("webhook_url", 0);


          const body = {
            number,
            prompt,
            agent_id: agentId,
            webhook_url: webhookUrl,
          };

          const response = await fetch(`${SETU_API_BASE_URL}voiceai/api/calls`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
            },
            body: JSON.stringify(body),
          });

          const data = await response.json();

          if (!response.ok) {
            throw new RuntimeError(
              this.getIntegration(),
              `Setu API request failed: ${data?.message || response.statusText}`,
            );
          }

          returnData.push({
            json: {
              call_id: data.call_id,
              session_id: data.session_id,
              phone_number: data.phone_number,
              agent_id: data.agent_id,
              system_prompt: data.system_prompt,
              status: data.status,
            },
          });
          continue;
        }

        throw new RuntimeError(
          this.getIntegration(),
          `Unsupported resource/operation: ${resource}/${operation}`,
        );
      } catch (err) {
        throw err;
      }
    }

    return returnData;
  }
}