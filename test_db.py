import asyncio

main_loop = None

async def db_op():
    loop = asyncio.get_running_loop()
    print("DB op running in loop:", id(loop), "main:", id(main_loop))
    return "SUCCESS"

def run_db_op(coro):
    loop = asyncio.get_running_loop()
    if loop != main_loop:
        print("Delegating to main loop")
        fut = asyncio.run_coroutine_threadsafe(coro, main_loop)
        return asyncio.wrap_future(fut)
    else:
        return coro

async def agent_task():
    loop = asyncio.get_running_loop()
    print("Agent running in loop:", id(loop))
    res = await run_db_op(db_op())
    print("Agent got result:", res)

def agent_thread():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(agent_task())
    loop.close()

async def main():
    global main_loop
    main_loop = asyncio.get_running_loop()
    print("Main loop:", id(main_loop))
    
    import threading
    t = threading.Thread(target=agent_thread)
    t.start()
    
    # Keep main loop running to process threadsafe calls
    await asyncio.sleep(1)
    t.join()

asyncio.run(main())
