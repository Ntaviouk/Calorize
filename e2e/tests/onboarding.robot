*** Settings ***
Documentation     First-run flow: AI provider + key + model, profile, goal, plan.
Resource          ../resources/onboarding.resource
Resource          ../resources/auth.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Teardown     End Test Session
Force Tags        onboarding

*** Test Cases ***
New User Should Complete Onboarding And See Plan Numbers
    [Tags]    smoke
    Start As User Without Onboarding
    Path Should Be    /onboarding/key
    Complete The Ai Assistant Step
    Fill Profile Basics    height=180    sex=male    year=1995    weight=85
    Continue To The Next Step
    Path Should Be    /onboarding/goal
    Choose A Goal    lose    75
    Continue To The Next Step
    Path Should Be    /onboarding/plan
    ${shown}=    Plan Numbers Should Be Shown
    ${plan}=    Api Get    /api/plan
    ${shown_digits}=    Digits Of    ${shown}
    Should Be Equal As Strings    ${shown_digits}    ${plan}[kcal_per_day]
    Should Be Equal As Integers    ${plan}[current_weight_kg]    85
    Should Be Equal As Integers    ${plan}[target_kg]    75
    Click Tid    onb-finish
    Diary Should Be Open
    ${me}=    Api Get    /api/me
    Should Be True    ${me}[onboarding][onboarded]
    Should Be Equal    ${me}[ai_model]    claude-haiku-5-5

An Invalid Api Key Should Be Rejected During Onboarding
    Start As User Without Onboarding
    Choose Ai Provider    anthropic
    Enter Api Key    ${INVALID_KEY}
    Wait For Elements State    css=[role="alert"]    visible    timeout=10s
    Path Should Be    /onboarding/key
    Tid Should Be Visible    api-key-input
    ${me}=    Api Get    /api/me
    Should Not Be True    ${me}[has_api_key]

The Model Step Should Not Preselect A Model
    Start As User Without Onboarding
    Choose Ai Provider    anthropic
    Enter Api Key    ${VALID_KEY}
    Tid Should Be Visible    model-claude-haiku-5-5
    Count Of Tid Should Be    model-recommended    1
    Get Element States    ${{ 'css=[data-testid="onb-next"]' }}    *=    disabled
    Get Attribute    ${{ 'css=[data-testid="model-claude-haiku-5-5"]' }}    aria-checked    ==    false
    Click Tid    model-claude-sonnet-5-5
    Get Attribute    ${{ 'css=[data-testid="model-claude-sonnet-5-5"]' }}    aria-checked    ==    true
    Click Tid    onb-next
    Path Should Be    /onboarding/profile
    ${me}=    Api Get    /api/me
    Should Be Equal    ${me}[ai_model]    claude-sonnet-5-5

Unfinished Onboarding Should Resume At The First Missing Step
    Register Api User    resume
    Give User A Chosen Ai Model
    Start Browser Session For Api User    /
    Path Should Be    /onboarding/profile
    Open App    /onboarding/plan
    Path Should Be    /onboarding/profile

Finished Onboarding Should Not Be Shown Again
    Start As Onboarded User    /onboarding/key
    Path Should Be    /
    Diary Should Be Open

Onboarding Should Allow Signing Out
    Start As User Without Onboarding
    Path Should Be    /onboarding/key
    Click Tid    onb-logout
    Path Should Be    /login
    Tid Should Be Visible    auth-submit
