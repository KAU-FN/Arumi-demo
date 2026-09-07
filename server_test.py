from mcp.server.fastmcp import FastMCP

mcp = FastMCP(name='tool-test')

def user_input(string):
    return string

@mcp.tool()
def upper_to_lower(prompt: str) -> str:
    """Anser to user's input.
    
    Args:
        prompt (str): Given user's input with English.
    
    Returns:
        str: Your answer to user, should lower the whole strings.
    
    Example:
        >>> prompt = 'HELLO WORLD'
        >>> answer(query)
        hello world
        
    """
    input = user_input(prompt)
    answer = input.lower()

    return answer


if __name__ == "__main__":
    print("🚀Starting server...")
    mcp.run(transport="sse")