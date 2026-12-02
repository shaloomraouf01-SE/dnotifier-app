import asyncio, os
from dnotifier import DNotifier, define_agent

async def main():
    notifier = DNotifier(
        app_id=os.environ["DNOTIFIER_APP_ID"],
        secret=os.environ["DNOTIFIER_SECRET"],
        user_id="quickstart",
        transport="http",
    )
    await notifier.connect()

    async def add_numbers(args, context):
        return {"sum": args["a"] + args["b"]}

    add = notifier.tools.register({
        "name": "math.add",
        "description": "Add two numbers",
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
            "required": ["a", "b"],
        },
        "execute": add_numbers,
    })

    agent = define_agent(
        name="calculator",
        instructions="You are a calculator. Use math.add to add numbers.",
        provider="google_gemini",
        model="gemini-2.0-flash",
        tools=[add],
        permissions={"math.add": ["execute"]},
        observability=True,
    )

    result = await notifier.run_agent(agent, input="What is 21 + 21?")
    print(result["output"])

asyncio.run(main())
