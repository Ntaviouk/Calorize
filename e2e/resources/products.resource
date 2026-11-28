*** Settings ***
Documentation     Page object: product catalog (own products) and the create/edit form.
Resource          common.resource

*** Keywords ***
Open Products Page
    Open App    /products
    Tid Should Be Visible    products-add

Fill Product Form
    [Arguments]    ${title}    ${kcal}    ${proteins}=0    ${fats}=0    ${carbs}=0
    Tid Should Be Visible    product-form
    Fill Tid    pf-title    ${title}
    Fill Tid    pf-calories    ${kcal}
    Fill Tid    pf-proteins    ${proteins}
    Fill Tid    pf-fats    ${fats}
    Fill Tid    pf-carbohydrates    ${carbs}

Save Product Form
    Click Tid    pf-save
    Tid Should Be Gone    product-form

Product Should Be Listed
    [Arguments]    ${title}
    Wait For Elements State    css=[data-testid="product-row-title"]:has-text("${title}")    visible    timeout=10s

Product Should Not Be Listed
    [Arguments]    ${title}
    Wait For Elements State    css=[data-testid="product-row-title"]:has-text("${title}")    detached    timeout=10s
