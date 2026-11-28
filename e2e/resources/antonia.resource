*** Settings ***
Documentation     Page object: Antonia chat (composer, bottom sheet, chat page, action cards).
Resource          common.resource

*** Keywords ***
Send Message To Antonia
    [Arguments]    ${text}
    Fill Tid    composer-input    ${text}
    Click Tid    composer-send

Antonia Sheet Should Be Open
    Tid Should Be Visible    antonia-sheet

Antonia Sheet Should Be Closed
    Tid Should Be Gone    antonia-sheet

Antonia Should Have Replied
    [Arguments]    ${text}
    Wait For Elements State    css=[data-testid="chat-assistant-msg"]:has-text("${text}")    visible    timeout=20s

Action Card Should Be Shown
    [Arguments]    ${type}
    Wait For Elements State    css=[data-testid="chat-action"][data-action-type="${type}"]    visible    timeout=20s

Open Action Card
    [Arguments]    ${type}
    Click    css=[data-testid="chat-action"][data-action-type="${type}"]

Wait Until Antonia Is Idle
    Tid Should Be Gone    chat-typing    30s

Clear Antonia History
    Click Tid    chat-clear
    Tid Should Be Visible    confirm-dialog
    Click Tid    confirm-ok
    Toast Should Be Shown    ok
