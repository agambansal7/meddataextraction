"""Study management API endpoints."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.models.study import Study, Variable
from app.schemas.study import (
    StudyCreate,
    StudyUpdate,
    StudyResponse,
    VariableCreate,
    VariableUpdate,
    VariableResponse,
)

router = APIRouter()


@router.get("/", response_model=List[StudyResponse])
async def list_studies(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all studies for the current user."""
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.owner_id == current_user.id)
        .offset(skip)
        .limit(limit)
    )
    studies = result.scalars().all()
    return studies


@router.post("/", response_model=StudyResponse, status_code=status.HTTP_201_CREATED)
async def create_study(
    study_data: StudyCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new study."""
    study = Study(
        **study_data.model_dump(),
        owner_id=current_user.id,
    )
    db.add(study)
    await db.commit()
    await db.refresh(study)

    # Load variables relationship
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == study.id)
    )
    return result.scalar_one()


@router.get("/{study_id}", response_model=StudyResponse)
async def get_study(
    study_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a study by ID."""
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study not found",
        )

    return study


@router.patch("/{study_id}", response_model=StudyResponse)
async def update_study(
    study_id: UUID,
    study_data: StudyUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a study."""
    result = await db.execute(
        select(Study)
        .options(selectinload(Study.variables))
        .where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study not found",
        )

    update_data = study_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(study, field, value)

    await db.commit()
    await db.refresh(study)

    return study


@router.delete("/{study_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_study(
    study_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a study."""
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    study = result.scalar_one_or_none()

    if not study:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study not found",
        )

    await db.delete(study)
    await db.commit()


# Variable endpoints

@router.get("/{study_id}/variables", response_model=List[VariableResponse])
async def list_variables(
    study_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all variables for a study."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    result = await db.execute(
        select(Variable)
        .where(Variable.study_id == study_id)
        .order_by(Variable.sort_order)
    )
    return result.scalars().all()


@router.post("/{study_id}/variables", response_model=VariableResponse, status_code=201)
async def create_variable(
    study_id: UUID,
    variable_data: VariableCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new variable for a study."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    variable = Variable(
        **variable_data.model_dump(),
        study_id=study_id,
    )
    db.add(variable)
    await db.commit()
    await db.refresh(variable)

    return variable


@router.patch("/{study_id}/variables/{variable_id}", response_model=VariableResponse)
async def update_variable(
    study_id: UUID,
    variable_id: UUID,
    variable_data: VariableUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a variable."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    result = await db.execute(
        select(Variable).where(Variable.id == variable_id, Variable.study_id == study_id)
    )
    variable = result.scalar_one_or_none()

    if not variable:
        raise HTTPException(status_code=404, detail="Variable not found")

    update_data = variable_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(variable, field, value)

    await db.commit()
    await db.refresh(variable)

    return variable


@router.delete("/{study_id}/variables/{variable_id}", status_code=204)
async def delete_variable(
    study_id: UUID,
    variable_id: UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a variable."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    result = await db.execute(
        select(Variable).where(Variable.id == variable_id, Variable.study_id == study_id)
    )
    variable = result.scalar_one_or_none()

    if not variable:
        raise HTTPException(status_code=404, detail="Variable not found")

    await db.delete(variable)
    await db.commit()


@router.post("/{study_id}/variables/bulk", response_model=List[VariableResponse], status_code=201)
async def create_variables_bulk(
    study_id: UUID,
    variables_data: List[VariableCreate],
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Create multiple variables at once."""
    # Verify study access
    result = await db.execute(
        select(Study).where(Study.id == study_id, Study.owner_id == current_user.id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Study not found")

    variables = []
    for i, var_data in enumerate(variables_data):
        var = Variable(
            **var_data.model_dump(),
            study_id=study_id,
            sort_order=var_data.sort_order or i,
        )
        db.add(var)
        variables.append(var)

    await db.commit()

    # Refresh all
    for var in variables:
        await db.refresh(var)

    return variables
