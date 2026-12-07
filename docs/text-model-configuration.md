# Text model configuration

The default is `glm-4.7-flash` (free). To use the paid FlashX model, set
`GLM_TEXT_MODEL=glm-4.7-flashx` in the server environment and restart or redeploy.
In Render, use the service's Environment settings. For Docker Compose, put this
setting in the local `.env` file. A direct Python launch needs the environment
variable exported by its launcher.

This setting applies to chat and model-assisted meal planning, which share the
text adapter. It does not change photo recognition: vision remains
`glm-4.6v-flash`. Direct meal queries and deterministic swaps still avoid model
calls. Unsupported model names fail at startup instead of silently selecting a
different model. To revert, set `GLM_TEXT_MODEL=glm-4.7-flash` and restart.

Check `/api/model-status` after restarting to see the configured model. This
endpoint does not call the provider or verify connectivity. A real request is
needed to verify a paid model, and each model call can incur charges, including
additional planning or revision calls within one user action.

## Billing

Recharge through the BigModel account's Finance > Account recharge page:
https://bigmodel.cn/finance-center/finance/pay

As checked on December 7, 2026, the recharge form accepts a custom amount of
CNY 10 and offers Alipay and WeChat. Payment completion remains a manual step.
Finance overview offers a low-balance SMS alert. An alert is not a hard spending
cap. This application does not enforce an account-wide monetary limit; provider
billing and any account-level caps must be checked separately. Do not assume
that a prepaid balance guarantees an exact maximum charge.
